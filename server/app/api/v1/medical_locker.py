import asyncio
import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from jose import JWTError, jwt

from app.api.deps import RoleChecker
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.time import utc_now
from app.db.session import get_db
from app.models.medical_record import (
    HealthDocument,
    HealthDocumentEvent,
    MedicalDocumentShare,
    MedicalLockerPin,
    MedicalLockerSession,
)
from app.models.whatsapp import WhatsAppVerification
from app.api.deps import verify_password
from app.api.v1 import whatsapp as whatsapp_api
from app.services.whatsapp_service import verify_otp
from app.models.user import User, UserRole
from app.schemas.health_document import (
    HealthDocumentResponse,
    HealthDocumentUpdate,
    HealthDocumentEventResponse,
    MedicalDocumentShareAccess,
    MedicalDocumentShareCreate,
    MedicalDocumentShareCreated,
    MedicalDocumentShareResponse,
    MedicalLockerPinInput,
    MedicalLockerPinSetup,
    MedicalLockerPinChange,
    MedicalLockerPinReset,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/medical-locker", tags=["Medical Locker"])
allow_patient = RoleChecker([UserRole.PATIENT])
STORAGE_DIR = Path(__file__).resolve().parents[3] / "storage" / "medical-locker"
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
ALLOWED_FORMATS = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
}


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _share_response(share: MedicalDocumentShare) -> dict:
    if share.revoked_at is not None:
        share_status = "revoked"
    elif _as_utc(share.expires_at) <= utc_now():
        share_status = "expired"
    else:
        share_status = "active"
    return {
        "id": share.id,
        "recipient": share.recipient,
        "status": share_status,
        "expires_at": share.expires_at,
        "revoked_at": share.revoked_at,
        "access_count": share.access_count,
        "last_accessed_at": share.last_accessed_at,
        "created_at": share.created_at,
    }


def _record_document_event(
    db: AsyncSession,
    patient_id: int,
    document_id: str | None,
    document_name: str,
    event_type: str,
    summary: str,
) -> None:
    db.add(
        HealthDocumentEvent(
            patient_id=patient_id,
            document_id=document_id,
            document_name=document_name,
            event_type=event_type,
            summary=summary,
        )
    )


def _cipher() -> Fernet:
    master_key = settings.MEDICAL_STORAGE_ENCRYPTION_KEY or settings.SECRET_KEY
    key_material = hashlib.sha256(
        f"healthbridge-medical-locker:{master_key}".encode("utf-8")
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def _safe_filename(filename: str) -> str:
    return filename.replace("\\", "/").rsplit("/", 1)[-1][:255]


def _content_fingerprint(patient_id: int, content: bytes) -> str:
    key = (
        settings.MEDICAL_STORAGE_ENCRYPTION_KEY or settings.SECRET_KEY
    ).encode("utf-8")
    patient_scope = patient_id.to_bytes(8, byteorder="big", signed=False)
    return hmac.new(key, patient_scope + content, hashlib.sha256).hexdigest()


def _infer_category(filename: str, requested_category: str) -> str:
    if requested_category.strip().lower() != "other":
        return requested_category.strip()
    normalized_name = filename.lower().replace("-", " ")
    if any(term in normalized_name for term in ("lab", "blood", "urine", "test result")):
        return "Lab report"
    if any(term in normalized_name for term in ("prescription", "rx")):
        return "Prescription"
    if any(
        term in normalized_name
        for term in ("x ray", "xray", "mri", "ct scan", "ultrasound", "imaging")
    ):
        return "Imaging"
    if any(term in normalized_name for term in ("discharge", "hospital summary")):
        return "Discharge summary"
    if any(term in normalized_name for term in ("vaccination", "vaccine", "immunization")):
        return "Vaccination"
    if "insurance" in normalized_name:
        return "Insurance"
    return requested_category.strip() or "Other"


def _validate_document(filename: str, content_type: str, content: bytes) -> str:
    safe_name = _safe_filename(filename)
    extension = Path(safe_name).suffix.lower()
    expected = ALLOWED_FORMATS.get(extension)
    if expected is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF, JPG, JPEG, and PNG documents are supported.",
        )
    expected_type, signature = expected
    if content_type != expected_type or not content.startswith(signature):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The file content does not match its supported document format.",
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Documents must be 15 MB or smaller.",
        )
    return safe_name


async def _write_encrypted(path: Path, content: bytes) -> None:
    encrypted = _cipher().encrypt(content)
    await asyncio.to_thread(path.parent.mkdir, parents=True, exist_ok=True)
    await asyncio.to_thread(path.write_bytes, encrypted)


async def _read_decrypted(path: Path) -> bytes:
    encrypted = await asyncio.to_thread(path.read_bytes)
    try:
        return _cipher().decrypt(encrypted)
    except InvalidToken as exc:
        logger.exception("Unable to decrypt medical locker document.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to read this document. Please contact support.",
        ) from exc


async def _remove_unregistered_file(path: Path) -> None:
    try:
        await asyncio.to_thread(path.unlink, missing_ok=True)
    except OSError:
        logger.exception("Unable to remove an unregistered locker upload.")


from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_pin_hasher = PasswordHasher()
LOCKER_SESSION_MINUTES = 5
PIN_LOCK_MINUTES = 15


def _hash_pin(pin: str) -> str:
    return _pin_hasher.hash(pin)


def _verify_pin(pin: str, pin_hash: str) -> bool:
    try:
        return _pin_hasher.verify(pin_hash, pin)
    except (VerifyMismatchError, ValueError):
        return False


def _locker_pin_error(detail: str = "PIN verification failed.") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


async def _require_locker_access(
    x_locker_token: str | None = Header(default=None, alias="X-Locker-Token"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
) -> User:
    pin_record = await db.get(MedicalLockerPin, current_user.id)
    # Preserve compatibility for accounts that have not entered the PIN setup
    # flow yet. Once configured, every owner-facing locker call requires a session.
    if pin_record is None:
        return current_user
    if not x_locker_token:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Medical locker is locked.",
        )
    try:
        payload = jwt.decode(
            x_locker_token,
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )
        session_id = payload.get("locker_session")
        subject = int(payload.get("sub"))
        if payload.get("purpose") != "medical_locker" or subject != current_user.id:
            raise JWTError("Invalid locker token")
    except (JWTError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Medical locker is locked.",
        ) from None

    session = await db.get(MedicalLockerSession, session_id)
    now = utc_now()
    if (
        session is None
        or session.patient_id != current_user.id
        or _as_utc(session.expires_at) <= now
        or _as_utc(session.last_activity_at) + timedelta(minutes=LOCKER_SESSION_MINUTES) <= now
    ):
        if session is not None:
            await db.delete(session)
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Medical locker session has expired.",
        )
    session.last_activity_at = now
    await db.commit()
    return current_user


@router.get("/pin/status")
async def get_locker_pin_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    pin_record = await db.get(MedicalLockerPin, current_user.id)
    return {
        "configured": pin_record is not None,
        "locked": bool(
            pin_record
            and pin_record.locked_until
            and _as_utc(pin_record.locked_until) > utc_now()
        ),
        "locked_until": pin_record.locked_until if pin_record else None,
    }


@router.post("/pin/setup")
async def setup_locker_pin(
    payload: MedicalLockerPinSetup,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    if payload.pin != payload.confirm_pin:
        raise HTTPException(status_code=400, detail="PIN entries do not match.")
    existing = await db.get(MedicalLockerPin, current_user.id)
    if existing is not None:
        raise HTTPException(status_code=409, detail="A locker PIN is already configured.")
    db.add(MedicalLockerPin(patient_id=current_user.id, pin_hash=_hash_pin(payload.pin)))
    await db.commit()
    logger.warning("Security event: medical locker PIN configured for patient_id=%s", current_user.id)
    return {"detail": "Medical locker PIN configured."}


@router.post("/pin/verify")
async def verify_locker_pin(
    payload: MedicalLockerPinInput,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    pin_record = await db.get(MedicalLockerPin, current_user.id)
    if pin_record is None:
        raise HTTPException(status_code=400, detail="Set up your locker PIN first.")
    now = utc_now()
    if pin_record.locked_until and _as_utc(pin_record.locked_until) > now:
        logger.warning("Security event: locker PIN verification blocked for patient_id=%s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="PIN verification is temporarily locked.",
        )
    if pin_record.failed_attempts:
        await asyncio.sleep(min(8, 0.25 * (2 ** min(pin_record.failed_attempts - 1, 5))))
    valid = _verify_pin(payload.pin, pin_record.pin_hash)
    if not valid:
        pin_record.failed_attempts += 1
        if pin_record.failed_attempts >= 5:
            pin_record.locked_until = now + timedelta(minutes=PIN_LOCK_MINUTES)
            pin_record.failed_attempts = 0
        await db.commit()
        logger.warning("Security event: failed locker PIN verification for patient_id=%s", current_user.id)
        raise _locker_pin_error("PIN verification failed.")

    pin_record.failed_attempts = 0
    pin_record.locked_until = None
    session_id = str(uuid.uuid4())
    expires = now + timedelta(minutes=LOCKER_SESSION_MINUTES)
    db.add(
        MedicalLockerSession(
            id=session_id,
            patient_id=current_user.id,
            expires_at=expires,
            last_activity_at=now,
        )
    )
    await db.commit()
    token = jwt.encode(
        {
            "sub": str(current_user.id),
            "purpose": "medical_locker",
            "locker_session": session_id,
            "exp": expires,
        },
        settings.SECRET_KEY,
        algorithm="HS256",
    )
    logger.warning("Security event: locker PIN verification succeeded for patient_id=%s", current_user.id)
    return {
        "locker_token": token,
        "expires_at": expires,
        "expires_in_seconds": LOCKER_SESSION_MINUTES * 60,
    }


@router.post("/pin/change")
async def change_locker_pin(
    payload: MedicalLockerPinChange,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    if payload.new_pin != payload.confirm_pin:
        raise HTTPException(status_code=400, detail="New PIN entries do not match.")
    pin_record = await db.get(MedicalLockerPin, current_user.id)
    if pin_record is None:
        raise HTTPException(status_code=400, detail="Set up your locker PIN first.")
    if not _verify_pin(payload.current_pin, pin_record.pin_hash):
        logger.warning("Security event: failed locker PIN change for patient_id=%s", current_user.id)
        raise HTTPException(status_code=401, detail="Current PIN is incorrect.")
    pin_record.pin_hash = _hash_pin(payload.new_pin)
    pin_record.failed_attempts = 0
    pin_record.locked_until = None
    # Invalidates all currently unlocked locker sessions.
    for session in (await db.execute(
        select(MedicalLockerSession).where(MedicalLockerSession.patient_id == current_user.id)
    )).scalars().all():
        await db.delete(session)
    await db.commit()
    logger.warning("Security event: locker PIN changed for patient_id=%s", current_user.id)
    return {"detail": "Medical locker PIN changed."}


@router.post("/pin/reset/request-otp")
async def request_locker_pin_reset_otp(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == current_user.id
        )
    )
    if verification is None:
        raise HTTPException(status_code=400, detail="A verified contact method is required.")
    await whatsapp_api._send_verification(db, current_user, verification)
    return {"detail": "Identity verification OTP sent."}


@router.post("/pin/reset")
async def reset_locker_pin(
    payload: MedicalLockerPinReset,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    if payload.new_pin != payload.confirm_pin:
        raise HTTPException(status_code=400, detail="New PIN entries do not match.")
    if not verify_password(payload.password, current_user.hashed_password):
        raise HTTPException(status_code=401, detail="Account re-authentication failed.")

    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == current_user.id
        )
    )
    verified = (
        verification is not None
        and verification.verified_at is not None
        and _as_utc(verification.verified_at) >= utc_now() - timedelta(minutes=15)
    )
    if payload.otp and verification is not None and verification.otp_hash:
        if not verify_otp(payload.otp, verification.otp_hash):
            raise HTTPException(status_code=400, detail="Identity verification failed.")
        verification.verified_at = utc_now()
        verification.otp_hash = None
        verified = True
    if not verified:
        raise HTTPException(status_code=403, detail="Verified identity is required for PIN reset.")

    pin_record = await db.get(MedicalLockerPin, current_user.id)
    if pin_record is None:
        pin_record = MedicalLockerPin(patient_id=current_user.id, pin_hash=_hash_pin(payload.new_pin))
        db.add(pin_record)
    else:
        pin_record.pin_hash = _hash_pin(payload.new_pin)
        pin_record.failed_attempts = 0
        pin_record.locked_until = None
    for session in (await db.execute(
        select(MedicalLockerSession).where(MedicalLockerSession.patient_id == current_user.id)
    )).scalars().all():
        await db.delete(session)
    await db.commit()
    logger.warning("Security event: locker PIN reset for patient_id=%s", current_user.id)
    return {"detail": "Medical locker PIN reset."}


@router.post("/lock")
async def lock_locker(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    sessions = (
        await db.execute(
            select(MedicalLockerSession).where(
                MedicalLockerSession.patient_id == current_user.id
            )
        )
    ).scalars().all()
    for session in sessions:
        await db.delete(session)
    await db.commit()
    logger.warning("Security event: medical locker manually locked for patient_id=%s", current_user.id)
    return {"detail": "Medical locker locked."}


@router.post(
    "/documents",
    response_model=HealthDocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form(default="Other", max_length=50),
    folder: str = Form(default="", max_length=500),
    description: str | None = Form(default=None, max_length=5000),
    tags: str = Form(default=""),
    doctor: str | None = Form(default=None, max_length=200),
    facility: str | None = Form(default=None, max_length=200),
    document_date: date | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    filename = _safe_filename(file.filename or "")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    filename = _validate_document(filename, file.content_type or "", content)
    fingerprint = _content_fingerprint(current_user.id, content)
    duplicate_id = await db.scalar(
        select(HealthDocument.id).where(
            HealthDocument.patient_id == current_user.id,
            HealthDocument.content_fingerprint == fingerprint,
        )
    )
    if duplicate_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This file is already stored in your medical locker.",
        )
    parsed_tags = [tag.strip()[:50] for tag in tags.split(",") if tag.strip()][:30]
    document_id = str(uuid.uuid4())
    storage_key = str(uuid.uuid4())
    storage_path = STORAGE_DIR / f"{storage_key}.enc"
    await _write_encrypted(storage_path, content)

    document = HealthDocument(
        id=document_id,
        patient_id=current_user.id,
        name=filename,
        original_filename=filename,
        storage_key=storage_key,
        content_fingerprint=fingerprint,
        content_type=ALLOWED_FORMATS[Path(filename).suffix.lower()][0],
        size_bytes=len(content),
        category=_infer_category(filename, category),
        folder=folder.strip().strip("/"),
        description=description,
        tags=parsed_tags,
        doctor=doctor,
        facility=facility,
        document_date=document_date,
    )
    db.add(document)
    _record_document_event(
        db,
        current_user.id,
        document.id,
        document.name,
        "uploaded",
        "Document uploaded to your medical locker.",
    )
    try:
        await db.commit()
        await db.refresh(document)
    except IntegrityError as exc:
        await db.rollback()
        await _remove_unregistered_file(storage_path)
        duplicate_id = await db.scalar(
            select(HealthDocument.id).where(
                HealthDocument.patient_id == current_user.id,
                HealthDocument.content_fingerprint == fingerprint,
            )
        )
        if duplicate_id is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This file is already stored in your medical locker.",
            ) from exc
        raise
    except Exception:
        await db.rollback()
        await _remove_unregistered_file(storage_path)
        raise
    return document


@router.post(
    "/documents/{document_id}/shares",
    response_model=MedicalDocumentShareCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_document_share(
    document_id: str,
    share_in: MedicalDocumentShareCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    document = await db.scalar(
        select(HealthDocument).where(
            HealthDocument.id == document_id,
            HealthDocument.patient_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    token = secrets.token_urlsafe(32)
    share = MedicalDocumentShare(
        id=str(uuid.uuid4()),
        document_id=document.id,
        patient_id=current_user.id,
        recipient=share_in.recipient.strip() if share_in.recipient else None,
        token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(),
        expires_at=utc_now() + timedelta(hours=share_in.expires_in_hours),
    )
    db.add(share)
    _record_document_event(
        db,
        current_user.id,
        document.id,
        document.name,
        "shared",
        "A temporary read-only share link was created.",
    )
    await db.commit()
    await db.refresh(share)
    return {
        **_share_response(share),
        "token": token,
    }


@router.get(
    "/documents/{document_id}/shares",
    response_model=list[MedicalDocumentShareResponse],
)
async def list_document_shares(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    document = await db.scalar(
        select(HealthDocument.id).where(
            HealthDocument.id == document_id,
            HealthDocument.patient_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    result = await db.execute(
        select(MedicalDocumentShare)
        .where(
            MedicalDocumentShare.document_id == document_id,
            MedicalDocumentShare.patient_id == current_user.id,
        )
        .order_by(MedicalDocumentShare.created_at.desc())
    )
    return [_share_response(share) for share in result.scalars().all()]


@router.delete(
    "/documents/{document_id}/shares/{share_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_document_share(
    document_id: str,
    share_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    share = await db.scalar(
        select(MedicalDocumentShare).where(
            MedicalDocumentShare.id == share_id,
            MedicalDocumentShare.document_id == document_id,
            MedicalDocumentShare.patient_id == current_user.id,
        )
    )
    if share is None:
        raise HTTPException(status_code=404, detail="Share link not found.")
    if share.revoked_at is None:
        document = await db.get(HealthDocument, share.document_id)
        share.revoked_at = utc_now()
        if document is not None:
            _record_document_event(
                db,
                current_user.id,
                document.id,
                document.name,
                "share_revoked",
                "A temporary share link was revoked.",
            )
        await db.commit()


@router.post("/shared/access")
@limiter.limit("30/minute")
async def access_shared_document(
    request: Request,
    access_in: MedicalDocumentShareAccess,
    db: AsyncSession = Depends(get_db),
):
    token_hash = hashlib.sha256(access_in.token.encode("utf-8")).hexdigest()
    share = await db.scalar(
        select(MedicalDocumentShare).where(
            MedicalDocumentShare.token_hash == token_hash
        )
    )
    now = utc_now()
    if (
        share is None
        or share.revoked_at is not None
        or _as_utc(share.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This shared document is unavailable or has expired.",
        )

    document = await db.get(HealthDocument, share.document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This shared document is unavailable or has expired.",
        )
    try:
        content = await _read_decrypted(STORAGE_DIR / f"{document.storage_key}.enc")
    except FileNotFoundError as exc:
        logger.exception("Shared medical locker document content is missing.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document content is temporarily unavailable.",
        ) from exc

    share.access_count += 1
    share.last_accessed_at = now
    _record_document_event(
        db,
        share.patient_id,
        document.id,
        document.name,
        "share_accessed",
        "A temporary share link was accessed.",
    )
    await db.commit()
    return Response(
        content=content,
        media_type=document.content_type,
        headers={
            "Content-Disposition": (
                f"inline; filename*=UTF-8''{quote(document.original_filename)}"
            ),
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents", response_model=list[HealthDocumentResponse])
async def list_documents(
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=50),
    uploaded_after: date | None = None,
    uploaded_before: date | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    query = select(HealthDocument).where(HealthDocument.patient_id == current_user.id)
    if search:
        query = query.where(
            HealthDocument.name.ilike(f"%{search.strip()}%")
            | HealthDocument.doctor.ilike(f"%{search.strip()}%")
            | HealthDocument.facility.ilike(f"%{search.strip()}%")
        )
    if category:
        query = query.where(HealthDocument.category == category)
    if uploaded_after:
        query = query.where(HealthDocument.created_at >= uploaded_after)
    if uploaded_before:
        query = query.where(
            HealthDocument.created_at < uploaded_before + timedelta(days=1)
        )
    result = await db.execute(query.order_by(HealthDocument.created_at.desc()))
    return result.scalars().all()


@router.get("/activity", response_model=list[HealthDocumentEventResponse])
async def list_document_activity(
    limit: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    result = await db.execute(
        select(HealthDocumentEvent)
        .where(HealthDocumentEvent.patient_id == current_user.id)
        .order_by(HealthDocumentEvent.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.patch("/documents/{document_id}", response_model=HealthDocumentResponse)
async def update_document(
    document_id: str,
    document_in: HealthDocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    document = await db.scalar(
        select(HealthDocument).where(
            HealthDocument.id == document_id,
            HealthDocument.patient_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    updates = document_in.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(document, field, value)
    if updates:
        _record_document_event(
            db,
            current_user.id,
            document.id,
            document.name,
            "updated",
            f"Document details updated: {', '.join(sorted(updates))}.",
        )
    await db.commit()
    await db.refresh(document)
    return document


@router.get("/documents/{document_id}/content")
async def get_document_content(
    document_id: str,
    download: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    document = await db.scalar(
        select(HealthDocument).where(
            HealthDocument.id == document_id,
            HealthDocument.patient_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = STORAGE_DIR / f"{document.storage_key}.enc"
    try:
        content = await _read_decrypted(path)
    except FileNotFoundError as exc:
        logger.exception("Medical locker document content is missing.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document content is temporarily unavailable.",
        ) from exc
    _record_document_event(
        db,
        current_user.id,
        document.id,
        document.name,
        "downloaded" if download else "previewed",
        "Document downloaded." if download else "Document previewed.",
    )
    await db.commit()
    disposition = "attachment" if download else "inline"
    encoded_filename = quote(document.original_filename)
    return Response(
        content=content,
        media_type=document.content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{encoded_filename}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
    locker_access: User = Depends(_require_locker_access),
):
    document = await db.scalar(
        select(HealthDocument).where(
            HealthDocument.id == document_id,
            HealthDocument.patient_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    storage_path = STORAGE_DIR / f"{document.storage_key}.enc"
    _record_document_event(
        db,
        current_user.id,
        document.id,
        document.name,
        "deleted",
        "Document deleted from your medical locker.",
    )
    await db.delete(document)
    await db.commit()
    try:
        await asyncio.to_thread(storage_path.unlink, missing_ok=True)
    except OSError as exc:
        logger.exception("Unable to remove deleted medical locker content.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Document metadata was deleted, but stored content cleanup failed.",
        ) from exc
