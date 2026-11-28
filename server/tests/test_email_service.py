from pydantic import SecretStr

from app.core.config import settings
from app.services import email as email_service


def test_smtp_sender_uses_tls_and_configured_authentication(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["connection"] = (host, port, timeout)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def starttls(self, *, context):
            sent["tls_context"] = context

        def login(self, username, password):
            sent["login"] = (username, password)

        def send_message(self, message):
            sent["message"] = message

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.test")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "healthbridge")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", SecretStr("smtp-secret-for-test"))
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "care@example.test")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)

    email_service._send_email_sync(
        "patient@example.test",
        "Verify your email",
        "Use this link to verify your account.",
    )

    assert sent["connection"] == ("smtp.example.test", 587, 15)
    assert sent["tls_context"] is not None
    assert sent["login"] == ("healthbridge", "smtp-secret-for-test")
    assert sent["message"]["To"] == "patient@example.test"
    assert sent["message"]["From"] == "care@example.test"
    assert sent["message"].get_content().strip() == "Use this link to verify your account."
