import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import hash_password
from app.db.session import get_db
from app.main import app
from app.models.user import User, UserRole


@pytest.mark.asyncio
async def test_login_supports_all_roles_and_admin_username(db_session):
    users = [
        User(
            email="login-patient@example.test",
            hashed_password=hash_password("PatientPass123!"),
            full_name="Login Patient",
            role=UserRole.PATIENT,
        ),
        User(
            email="login-doctor@example.test",
            hashed_password=hash_password("DoctorPass123!"),
            full_name="Login Doctor",
            role=UserRole.DOCTOR,
        ),
        User(
            email="login-admin@example.test",
            username="hb.admin",
            hashed_password=hash_password("AdminPassphrase567890!"),
            full_name="Login Admin",
            role=UserRole.ADMIN,
        ),
    ]
    db_session.add_all(users)
    await db_session.commit()

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app, client=("198.51.100.91", 12345))
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            for identifier, role in (
                ("login-patient@example.test", "PATIENT"),
                ("login-doctor@example.test", "DOCTOR"),
                ("HB.ADMIN", "ADMIN"),
            ):
                response = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "identifier": identifier,
                        "password": (
                            "PatientPass123!"
                            if role == "PATIENT"
                            else "DoctorPass123!"
                            if role == "DOCTOR"
                            else "AdminPassphrase567890!"
                        ),
                    },
                )
                assert response.status_code == 200
                assert response.json()["user"]["role"] == role
                assert response.json()["token_type"] == "bearer"

            legacy_email = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "login-admin@example.test",
                    "password": "AdminPassphrase567890!",
                },
            )
            assert legacy_email.status_code == 200
            assert legacy_email.json()["user"]["username"] == "hb.admin"

            malformed = await client.post(
                "/api/v1/auth/login",
                content="{invalid",
                headers={"Content-Type": "application/json"},
            )
            assert malformed.status_code == 400
    finally:
        app.dependency_overrides.pop(get_db, None)
