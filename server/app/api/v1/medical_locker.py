import asyncio
import base64
import hashlib
import logging
import uuid
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import RoleChecker
from app.core.config import settings
from app.db.session import get_db
from app.models.medical_record import HealthDocument
from app.models.user import User, UserRole
from app.schemas.health_document import HealthDocumentResponse, HealthDocumentUpdate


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


def _cipher() -> Fernet:
    master_key = settings.MEDICAL_STORAGE_ENCRYPTION_KEY or settings.SECRET_KEY
    key_material = hashlib.sha256(
        f"healthbridge-medical-locker:{master_key}".encode("utf-8")
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def _safe_filename(filename: str) -> str:
    return filename.replace("\\", "/").rsplit("/", 1)[-1][:255]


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
):
    filename = _safe_filename(file.filename or "")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    filename = _validate_document(filename, file.content_type or "", content)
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
        content_type=ALLOWED_FORMATS[Path(filename).suffix.lower()][0],
        size_bytes=len(content),
        category=category.strip() or "Other",
        folder=folder.strip().strip("/"),
        description=description,
        tags=parsed_tags,
        doctor=doctor,
        facility=facility,
        document_date=document_date,
    )
    db.add(document)
    try:
        await db.commit()
        await db.refresh(document)
    except Exception:
        await db.rollback()
        try:
            await asyncio.to_thread(storage_path.unlink, missing_ok=True)
        except OSError:
            logger.exception("Unable to remove an unregistered locker upload.")
        raise
    return document


@router.get("/documents", response_model=list[HealthDocumentResponse])
async def list_documents(
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=50),
    uploaded_after: date | None = None,
    uploaded_before: date | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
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


@router.patch("/documents/{document_id}", response_model=HealthDocumentResponse)
async def update_document(
    document_id: str,
    document_in: HealthDocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    document = await db.scalar(
        select(HealthDocument).where(
            HealthDocument.id == document_id,
            HealthDocument.patient_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    for field, value in document_in.model_dump(exclude_unset=True).items():
        setattr(document, field, value)
    await db.commit()
    await db.refresh(document)
    return document


@router.get("/documents/{document_id}/content")
async def get_document_content(
    document_id: str,
    download: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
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
