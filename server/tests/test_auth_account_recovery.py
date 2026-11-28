import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db.session import get_db
from app.core.time import utc_now
from app.main import app
from app.models.user import AccountActionToken, User, UserRole


@pytest_asyncio.fixture
async def auth_client(db_session, request):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    test_ip = f"198.51.100.{20 + (sum(request.node.name.encode()) % 200)}"
    transport = ASGITransport(app=app, client=(test_ip, 12345))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(get_db, None)


def _extract_token(messages, purpose):
    marker = f"/{purpose}?"
    body = next(body for _, _, body in reversed(messages) if marker in body)
    link = next(line for line in body.splitlines() if marker in line)
    return parse_qs(urlparse(link).query)["token"][0]


@pytest.mark.asyncio
async def test_registration_verification_and_password_reset_flow(
    auth_client,
    db_session,
    monkeypatch,
):
    import app.api.v1.auth as auth_api

    sent_messages = []
    monkeypatch.setattr(auth_api, "smtp_is_configured", lambda: True)

    async def capture_email(recipient, subject, body):
        sent_messages.append((recipient, subject, body))

    monkeypatch.setattr(auth_api, "send_email", capture_email)

    registration = await auth_client.post(
        "/api/v1/auth/register",
        json={
            "email": "recovery@example.test",
            "password": "InitialPassword123!",
            "full_name": "Recovery User",
            "role": "PATIENT",
        },
    )
    assert registration.status_code == 201
    assert registration.json()["email_verified"] is False

    login_before_verification = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "recovery@example.test",
            "password": "InitialPassword123!",
        },
    )
    assert login_before_verification.status_code == 403

    first_verification_token = _extract_token(sent_messages, "verify-email")
    resend = await auth_client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "recovery@example.test"},
    )
    assert resend.status_code == 202
    verification_token = _extract_token(sent_messages, "verify-email")
    assert verification_token != first_verification_token

    assert (
        await auth_client.post(
            "/api/v1/auth/verify-email",
            json={"token": first_verification_token},
        )
    ).status_code == 400
    verified = await auth_client.post(
        "/api/v1/auth/verify-email",
        json={"token": verification_token},
    )
    assert verified.status_code == 200
    assert (
        await auth_client.post(
            "/api/v1/auth/verify-email",
            json={"token": verification_token},
        )
    ).status_code == 400

    user = await db_session.scalar(
        select(User).where(User.email == "recovery@example.test")
    )
    assert user is not None
    user_id = user.id
    assert user.email_verified is True

    unknown_request = await auth_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "missing@example.test"},
    )
    reset_request = await auth_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "recovery@example.test"},
    )
    assert unknown_request.status_code == reset_request.status_code == 202
    assert unknown_request.json() == reset_request.json()

    reset_token = _extract_token(sent_messages, "reset-password")
    reset = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "ReplacementPassword456!",
        },
    )
    assert reset.status_code == 200
    replay = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "AnotherReplacementPassword789!",
        },
    )
    assert replay.status_code == 400

    old_password_login = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "recovery@example.test",
            "password": "InitialPassword123!",
        },
    )
    new_password_login = await auth_client.post(
        "/api/v1/auth/login",
        json={
            "email": "recovery@example.test",
            "password": "ReplacementPassword456!",
        },
    )
    assert old_password_login.status_code == 401
    assert new_password_login.status_code == 200

    await auth_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "recovery@example.test"},
    )
    expired_token = _extract_token(sent_messages, "reset-password")
    expired_token_hash = hashlib.sha256(expired_token.encode("utf-8")).hexdigest()
    stored_expired_token = await db_session.scalar(
        select(AccountActionToken).where(
            AccountActionToken.token_hash == expired_token_hash
        )
    )
    assert stored_expired_token is not None
    stored_expired_token.expires_at = utc_now() - timedelta(seconds=1)
    await db_session.commit()
    expired_response = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": expired_token,
            "password": "AnotherReplacementPassword789!",
        },
    )
    assert expired_response.status_code == 400

    token_rows = (
        await db_session.scalars(
            select(AccountActionToken).where(AccountActionToken.user_id == user_id)
        )
    ).all()
    assert all(len(token.token_hash) == 64 for token in token_rows)
    assert all(
        token.consumed_at is not None
        for token in token_rows
        if token.token_hash != expired_token_hash
    )
    assert next(
        token for token in token_rows if token.token_hash == expired_token_hash
    ).consumed_at is None


@pytest.mark.asyncio
async def test_registration_requires_smtp_configuration(auth_client, db_session, monkeypatch):
    import app.api.v1.auth as auth_api

    monkeypatch.setattr(auth_api, "smtp_is_configured", lambda: False)
    response = await auth_client.post(
        "/api/v1/auth/register",
        json={
            "email": "no-smtp@example.test",
            "password": "InitialPassword123!",
            "full_name": "No SMTP",
            "role": "PATIENT",
        },
    )

    assert response.status_code == 503
    assert await db_session.scalar(
        select(User.id).where(User.email == "no-smtp@example.test")
    ) is None


@pytest.mark.asyncio
async def test_admin_reset_requires_admin_password_policy(auth_client, db_session, monkeypatch):
    import app.api.v1.auth as auth_api

    sent_messages = []
    monkeypatch.setattr(auth_api, "smtp_is_configured", lambda: True)

    async def capture_email(recipient, subject, body):
        sent_messages.append((recipient, subject, body))

    monkeypatch.setattr(auth_api, "send_email", capture_email)
    user = User(
        email="reset-admin@example.test",
        username="resetadmin",
        hashed_password="hash",
        full_name="Reset Administrator",
        role=UserRole.ADMIN,
    )
    db_session.add(user)
    await db_session.commit()

    await auth_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": user.email},
    )
    token = _extract_token(sent_messages, "reset-password")
    response = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "short"},
    )
    assert response.status_code == 422
