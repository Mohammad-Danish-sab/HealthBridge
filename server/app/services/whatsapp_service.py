import hashlib
import hmac
import json
import secrets
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.time import utc_now
from app.models.whatsapp import (
    WhatsAppMessage,
    WhatsAppMessageDirection,
    WhatsAppMessageStatus,
    WhatsAppPreference,
    WhatsAppVerification,
)


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp: str) -> str:
    secret = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(secret, otp.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_otp(otp: str, otp_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(otp), otp_hash)


def verify_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    if not settings.WHATSAPP_APP_SECRET:
        return False
    if not signature or not signature.startswith("sha256="):
        return False
    expected = hmac.new(
        settings.WHATSAPP_APP_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature.removeprefix("sha256="))


def otp_expiry():
    return utc_now() + timedelta(minutes=settings.WHATSAPP_OTP_EXPIRY_MINUTES)


def resend_available():
    return utc_now() + timedelta(seconds=settings.WHATSAPP_OTP_RESEND_SECONDS)


def is_configured() -> bool:
    return bool(
        settings.WHATSAPP_PHONE_NUMBER_ID
        and settings.WHATSAPP_ACCESS_TOKEN
    )


async def send_template(
    *,
    recipient_phone: str,
    template_name: str,
    language_code: str,
    parameters: list[str] | None = None,
) -> dict:
    if not is_configured():
        raise RuntimeError("WhatsApp Cloud API is not configured.")

    components = []
    if parameters:
        components.append(
            {
                "type": "body",
                "parameters": [
                    {"type": "text", "text": parameter}
                    for parameter in parameters
                ],
            }
        )

    payload = {
        "messaging_product": "whatsapp",
        "to": recipient_phone.removeprefix("+"),
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
        },
    }
    if components:
        payload["template"]["components"] = components

    url = (
        f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
        f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
    try:
        body = response.json()
    except ValueError:
        body = {"error": {"message": response.text[:500]}}
    if response.is_error:
        message = body.get("error", {}).get("message", "WhatsApp send failed")
        raise RuntimeError(message)
    message_id = body.get("messages", [{}])[0].get("id")
    return {"provider_message_id": message_id, "payload": payload}


async def send_appointment_whatsapp(
    db: AsyncSession,
    *,
    user_id: int,
    template_name: str,
    parameters: list[str],
    consent_field: str = "appointment_notifications",
) -> WhatsAppMessage | None:
    verification = await db.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.user_id == user_id,
            WhatsAppVerification.verified_at.is_not(None),
        )
    )
    if verification is None:
        return None

    preference = await db.scalar(
        select(WhatsAppPreference).where(
            WhatsAppPreference.user_id == user_id
        )
    )
    if preference is not None and not getattr(preference, consent_field, True):
        return None

    message = WhatsAppMessage(
        user_id=user_id,
        direction=WhatsAppMessageDirection.OUTBOUND,
        status=WhatsAppMessageStatus.QUEUED,
        recipient_phone=verification.phone_e164,
        template_name=template_name,
        message_type="template",
        payload=json.dumps(parameters),
    )
    db.add(message)
    await db.commit()
    await db.refresh(message)

    try:
        result = await send_template(
            recipient_phone=verification.phone_e164,
            template_name=template_name,
            language_code=settings.WHATSAPP_OTP_TEMPLATE_LANGUAGE,
            parameters=parameters,
        )
        message.status = WhatsAppMessageStatus.SENT
        message.provider_message_id = result["provider_message_id"]
    except Exception as exc:
        message.status = WhatsAppMessageStatus.FAILED
        message.error = str(exc)[:2000]
        message.next_retry_at = utc_now()
    await db.commit()
    return message
