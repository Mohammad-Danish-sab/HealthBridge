import hashlib
import hmac

import pytest
from sqlalchemy import select

from app.api.deps import hash_password
from app.core.config import settings
from app.core.time import utc_now
from app.models.user import User, UserRole
from app.models.whatsapp import (
    WhatsAppMessageStatus,
    WhatsAppPreference,
    WhatsAppVerification,
)
from app.services.whatsapp_service import send_appointment_whatsapp


@pytest.mark.asyncio
async def test_whatsapp_status_start_verify_and_preferences(client, db_session, monkeypatch):
    db_session.add(
        User(
            email="whatsapp-patient@test.com",
            hashed_password=hash_password("Password123!"),
            full_name="WhatsApp Patient",
            role=UserRole.PATIENT,
        )
    )
    await db_session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": "whatsapp-patient@test.com", "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    status = await client.get("/api/v1/whatsapp/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["verified"] is False

    preferences = await client.patch(
        "/api/v1/whatsapp/preferences",
        headers=headers,
        json={"promotional_notifications": True, "medicine_reminders": False},
    )
    assert preferences.status_code == 200
    assert preferences.json()["promotional_notifications"] is True
    assert preferences.json()["medicine_reminders"] is False

    async def fake_send_template(**kwargs):
        return {"provider_message_id": "wamid.test", "payload": {}}

    monkeypatch.setattr(
        "app.api.v1.whatsapp.send_template",
        fake_send_template,
    )
    monkeypatch.setattr(
        "app.api.v1.whatsapp.generate_otp",
        lambda: "123456",
    )
    start = await client.post(
        "/api/v1/whatsapp/verification/start",
        headers=headers,
        json={"phone": "+1 (555) 123-4567"},
    )
    assert start.status_code == 200
    assert start.json()["phone"] == "+15551234567"

    verification = await db_session.scalar(
        select(WhatsAppVerification).where(
            WhatsAppVerification.phone_e164 == "+15551234567"
        )
    )
    assert verification is not None
    assert verification.otp_hash

    wrong = await client.post(
        "/api/v1/whatsapp/verification/verify",
        headers=headers,
        json={"otp": "000000"},
    )
    assert wrong.status_code == 400

    verified = await client.post(
        "/api/v1/whatsapp/verification/verify",
        headers=headers,
        json={"otp": "123456"},
    )
    assert verified.status_code == 200
    status = await client.get("/api/v1/whatsapp/status", headers=headers)
    assert status.json()["verified"] is True


@pytest.mark.asyncio
async def test_whatsapp_webhook_requires_valid_signature(client):
    original_secret = settings.WHATSAPP_APP_SECRET
    settings.WHATSAPP_APP_SECRET = "test-app-secret"
    body = b'{"entry":[]}'
    signature = hmac.new(
        b"test-app-secret",
        body,
        hashlib.sha256,
    ).hexdigest()
    try:
        invalid = await client.post(
            "/api/v1/whatsapp/webhook",
            content=body,
            headers={"x-hub-signature-256": "sha256=invalid"},
        )
        assert invalid.status_code == 401

        valid = await client.post(
            "/api/v1/whatsapp/webhook",
            content=body,
            headers={"x-hub-signature-256": f"sha256={signature}"},
        )
        assert valid.status_code == 200
        assert valid.json() == {"received": True}
    finally:
        settings.WHATSAPP_APP_SECRET = original_secret


@pytest.mark.asyncio
async def test_appointment_whatsapp_respects_verification_and_consent(
    db_session,
    monkeypatch,
):
    patient = User(
        email="appointment-whatsapp@example.test",
        hashed_password=hash_password("Password123!"),
        full_name="Appointment Patient",
        role=UserRole.PATIENT,
    )
    db_session.add(patient)
    await db_session.commit()
    await db_session.refresh(patient)

    db_session.add_all(
        [
            WhatsAppVerification(
                user_id=patient.id,
                phone_e164="+15551234567",
                verified_at=utc_now(),
            ),
            WhatsAppPreference(
                user_id=patient.id,
                appointment_notifications=True,
            ),
        ]
    )
    await db_session.commit()

    async def fake_send_template(**kwargs):
        return {"provider_message_id": "wamid.appointment", "payload": {}}

    monkeypatch.setattr(
        "app.services.whatsapp_service.send_template",
        fake_send_template,
    )

    message = await send_appointment_whatsapp(
        db_session,
        user_id=patient.id,
        template_name="healthbridge_appointment",
        parameters=["Appointment Patient", "42", "Dr. Smith", "Cardiology", "2026-12-09", "10:00"],
    )
    assert message is not None
    assert message.status == WhatsAppMessageStatus.SENT
    assert message.provider_message_id == "wamid.appointment"

    preference = await db_session.scalar(
        select(WhatsAppPreference).where(
            WhatsAppPreference.user_id == patient.id
        )
    )
    preference.appointment_notifications = False
    await db_session.commit()

    blocked = await send_appointment_whatsapp(
        db_session,
        user_id=patient.id,
        template_name="healthbridge_appointment",
        parameters=["Appointment Patient", "43"],
    )
    assert blocked is None
