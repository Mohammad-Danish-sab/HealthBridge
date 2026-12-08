import json
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import RoleChecker
from app.core.config import settings
from app.core.time import utc_now
from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.whatsapp import (
    WhatsAppMessage,
    WhatsAppMessageDirection,
    WhatsAppMessageStatus,
    WhatsAppPreference,
    WhatsAppVerification,
)
from app.schemas.whatsapp import (
    WhatsAppPreferenceResponse,
    WhatsAppPreferenceUpdate,
    WhatsAppStatusResponse,
    WhatsAppTemplateSend,
    WhatsAppVerificationCheck,
    WhatsAppVerificationStart,
)
from app.services.whatsapp_service import (
    generate_otp,
    hash_otp,
    otp_expiry,
    resend_available,
    send_template,
    verify_otp,
    verify_webhook_signature,
)

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp"])
allow_patient = RoleChecker([UserRole.PATIENT])
allow_admin = RoleChecker([UserRole.ADMIN])


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


async def _send_verification(
    db: AsyncSession,
    user: User,
    verification: WhatsAppVerification,
) -> None:
    otp = generate_otp()
    verification.otp_hash = hash_otp(otp)
    verification.expires_at = otp_expiry()
    verification.resend_available_at = resend_available()
    verification.attempts = 0
    verification.verified_at = None

    message = WhatsAppMessage(
        user_id=user.id,
        direction=WhatsAppMessageDirection.OUTBOUND,
        status=WhatsAppMessageStatus.QUEUED,
        recipient_phone=verification.phone_e164,
        template_name=settings.WHATSAPP_OTP_TEMPLATE_NAME,
        message_type="template",
        payload=json.dumps({"otp_requested": True}),
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)

    try:
        result = await send_template(
            recipient_phone=verification.phone_e164,
            template_name=settings.WHATSAPP_OTP_TEMPLATE_NAME,
            language_code=settings.WHATSAPP_OTP_TEMPLATE_LANGUAGE,
            parameters=[otp],
        )
        message.status = WhatsAppMessageStatus.SENT
        message.provider_message_id = result["provider_message_id"]
    except Exception as exc:
        message.status = WhatsAppMessageStatus.FAILED
        message.error = str(exc)[:2000]
        message.next_retry_at = utc_now()
    await db.commit()

    if message.status == WhatsAppMessageStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WhatsApp OTP could not be sent. Please try again later.",
        )


@router.post("/verification/start")
async def start_verification(
    payload: WhatsAppVerificationStart,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == current_user.id
        )
    )
    if verification is None:
        verification = WhatsAppVerification(
            user_id=current_user.id,
            phone_e164=payload.phone,
        )
        db.add(verification)
        await db.flush()
    elif (
        _as_aware(verification.resend_available_at)
        and _as_aware(verification.resend_available_at) > utc_now()
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait before requesting another OTP.",
        )

    verification.phone_e164 = payload.phone
    await _send_verification(db, current_user, verification)
    return {"detail": "Verification OTP sent.", "phone": payload.phone}


@router.post("/verification/resend")
async def resend_verification(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == current_user.id
        )
    )
    if verification is None:
        raise HTTPException(status_code=404, detail="No WhatsApp number configured.")
    if (
        _as_aware(verification.resend_available_at)
        and _as_aware(verification.resend_available_at) > utc_now()
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait before requesting another OTP.",
        )
    await _send_verification(db, current_user, verification)
    return {"detail": "Verification OTP resent."}


@router.post("/verification/verify")
async def verify_verification(
    payload: WhatsAppVerificationCheck,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == current_user.id
        )
    )
    if verification is None or verification.otp_hash is None:
        raise HTTPException(status_code=400, detail="Request a WhatsApp OTP first.")
    expires_at = _as_aware(verification.expires_at)
    if expires_at is None or expires_at <= utc_now():
        raise HTTPException(status_code=400, detail="OTP has expired.")
    if verification.attempts >= settings.WHATSAPP_OTP_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Maximum OTP attempts exceeded.")

    verification.attempts += 1
    if not verify_otp(payload.otp, verification.otp_hash):
        await db.commit()
        raise HTTPException(status_code=400, detail="Invalid OTP.")

    verification.verified_at = utc_now()
    verification.otp_hash = None
    await db.commit()
    return {"detail": "WhatsApp number verified.", "phone": verification.phone_e164}


@router.get("/status", response_model=WhatsAppStatusResponse)
async def get_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == current_user.id
        )
    )
    if verification is None:
        return WhatsAppStatusResponse(phone=None, verified=False)
    return WhatsAppStatusResponse(
        phone=verification.phone_e164,
        verified=verification.verified_at is not None,
        verified_at=verification.verified_at,
    )


@router.get("/preferences", response_model=WhatsAppPreferenceResponse)
async def get_preferences(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    preference = await db.scalar(
        select(WhatsAppPreference).where(
            WhatsAppPreference.user_id == current_user.id
        )
    )
    if preference is None:
        preference = WhatsAppPreference(user_id=current_user.id)
        db.add(preference)
        await db.commit()
        await db.refresh(preference)
    return preference


@router.patch("/preferences", response_model=WhatsAppPreferenceResponse)
async def update_preferences(
    payload: WhatsAppPreferenceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    preference = await db.scalar(
        select(WhatsAppPreference).where(
            WhatsAppPreference.user_id == current_user.id
        )
    )
    if preference is None:
        preference = WhatsAppPreference(user_id=current_user.id)
        db.add(preference)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(preference, field, value)
    await db.commit()
    await db.refresh(preference)
    return preference


@router.post("/admin/send-template")
async def send_admin_template(
    payload: WhatsAppTemplateSend,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_admin),
):
    recipient_phone = payload.phone
    recipient_user = None
    if payload.user_id is not None:
        recipient_user = await db.get(User, payload.user_id)
        if recipient_user is None:
            raise HTTPException(status_code=404, detail="Recipient user not found.")
        verification = await db.scalar(
            select(WhatsAppVerification).where(
                WhatsAppVerification.user_id == recipient_user.id
            )
        )
        if verification is None or verification.verified_at is None:
            raise HTTPException(status_code=400, detail="Recipient has no verified WhatsApp number.")
        recipient_phone = verification.phone_e164
    if recipient_phone is None:
        raise HTTPException(status_code=422, detail="Provide phone or user_id.")

    message = WhatsAppMessage(
        user_id=recipient_user.id if recipient_user else None,
        direction=WhatsAppMessageDirection.OUTBOUND,
        status=WhatsAppMessageStatus.QUEUED,
        recipient_phone=recipient_phone,
        template_name=payload.template_name,
        message_type="template",
        payload=json.dumps(payload.parameters),
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)
    try:
        result = await send_template(
            recipient_phone=recipient_phone,
            template_name=payload.template_name,
            language_code=payload.language_code,
            parameters=payload.parameters,
        )
        message.status = WhatsAppMessageStatus.SENT
        message.provider_message_id = result["provider_message_id"]
    except Exception as exc:
        message.status = WhatsAppMessageStatus.FAILED
        message.error = str(exc)[:2000]
        message.next_retry_at = utc_now()
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WhatsApp message could not be sent.",
        )
    await db.commit()
    return {"message_id": message.id, "provider_message_id": message.provider_message_id}


@router.get("/webhook")
async def verify_webhook(
    hub_mode: str | None = None,
    hub_verify_token: str | None = None,
    hub_challenge: str | None = None,
):
    if (
        hub_mode == "subscribe"
        and settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN
        and hub_verify_token == settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN
    ):
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=403, detail="Webhook verification failed.")


@router.post("/webhook")
async def receive_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    signature = request.headers.get("x-hub-signature-256")
    if not verify_webhook_signature(raw_body, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    body = json.loads(raw_body)
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for status_update in value.get("statuses", []):
                provider_id = status_update.get("id")
                provider_status = status_update.get("status")
                message = await db.scalar(
                    select(WhatsAppMessage).where(
                        WhatsAppMessage.provider_message_id == provider_id
                    )
                )
                if message is not None:
                    status_map = {
                        "sent": WhatsAppMessageStatus.SENT,
                        "delivered": WhatsAppMessageStatus.DELIVERED,
                        "read": WhatsAppMessageStatus.READ,
                        "failed": WhatsAppMessageStatus.FAILED,
                    }
                    message.status = status_map.get(provider_status, message.status)
                    if provider_status == "failed":
                        errors = status_update.get("errors", [])
                        message.error = json.dumps(errors)[:2000] if errors else None
            for incoming in value.get("messages", []):
                wa_id = incoming.get("from")
                phone = "+" + wa_id if wa_id and not wa_id.startswith("+") else wa_id
                verification = await db.scalar(
                    select(WhatsAppVerification).where(
                        WhatsAppVerification.phone_e164 == phone,
                        WhatsAppVerification.verified_at.is_not(None),
                    )
                )
                text = incoming.get("text", {}).get("body")
                db.add(
                    WhatsAppMessage(
                        user_id=verification.user_id if verification else None,
                        direction=WhatsAppMessageDirection.INBOUND,
                        status=WhatsAppMessageStatus.SENT,
                        recipient_phone=phone,
                        message_type=incoming.get("type", "text"),
                        provider_message_id=incoming.get("id"),
                        payload=json.dumps({"text": text} if text else incoming),
                    )
                )
    await db.commit()
    return {"received": True}
