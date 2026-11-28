import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings


class EmailDeliveryError(RuntimeError):
    pass


def smtp_is_configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_FROM_EMAIL)


def _send_email_sync(recipient: str, subject: str, body: str) -> None:
    if not smtp_is_configured():
        raise EmailDeliveryError("SMTP email delivery is not configured.")
    smtp_password = (
        settings.SMTP_PASSWORD.get_secret_value()
        if settings.SMTP_PASSWORD is not None
        else ""
    )
    if bool(settings.SMTP_USERNAME) != bool(smtp_password):
        raise EmailDeliveryError(
            "SMTP_USERNAME and SMTP_PASSWORD must either both be set or both be empty."
        )

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as client:
            if settings.SMTP_USE_TLS:
                client.starttls(context=ssl.create_default_context())
            if settings.SMTP_USERNAME and smtp_password:
                client.login(settings.SMTP_USERNAME, smtp_password)
            client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("The email could not be delivered.") from exc


async def send_email(recipient: str, subject: str, body: str) -> None:
    await asyncio.to_thread(_send_email_sync, recipient, subject, body)
