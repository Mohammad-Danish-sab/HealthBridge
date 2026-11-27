import pytest
from sqlalchemy import select

from app.bootstrap_admin import BootstrapSettings, create_initial_admin
from app.core.admin_identity import suggest_admin_username
from app.models.user import User, UserRole


def test_bootstrap_settings_load_non_secret_values_from_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ADMIN_BOOTSTRAP_EMAIL=admin@example.test\n"
        "ADMIN_BOOTSTRAP_USERNAME=health-admin\n"
        "ADMIN_BOOTSTRAP_FULL_NAME=Health Administrator\n"
        "ADMIN_BOOTSTRAP_PASSWORD=must-not-be-loaded\n",
        encoding="utf-8",
    )
    for key in (
        "ADMIN_BOOTSTRAP_EMAIL",
        "ADMIN_BOOTSTRAP_USERNAME",
        "ADMIN_BOOTSTRAP_FULL_NAME",
    ):
        monkeypatch.delenv(key, raising=False)

    configured = BootstrapSettings(_env_file=env_file)

    assert configured.ADMIN_BOOTSTRAP_EMAIL == "admin@example.test"
    assert configured.ADMIN_BOOTSTRAP_USERNAME == "health-admin"
    assert configured.ADMIN_BOOTSTRAP_FULL_NAME == "Health Administrator"
    assert not hasattr(configured, "ADMIN_BOOTSTRAP_PASSWORD")


@pytest.mark.parametrize(
    ("email", "expected"),
    [
        ("hbridge@admin.com", "hbridge"),
        ("health.bridge+ops@example.test", "health.bridge-ops"),
        ("ab@example.test", "healthbridge-admin"),
    ],
)
def test_suggest_admin_username_from_email(email, expected):
    assert suggest_admin_username(email) == expected


@pytest.mark.asyncio
async def test_bootstrap_creates_one_admin_with_normalized_email_and_username(db_session):
    admin = await create_initial_admin(
        db_session,
        email="  ADMIN@HEALTHBRIDGE.TEST ",
        username="  ADMIN  ",
        password="a-unique-long-admin-passphrase",
        full_name="  HealthBridge Admin  ",
    )

    assert admin.email == "admin@healthbridge.test"
    assert admin.username == "admin"
    assert admin.full_name == "HealthBridge Admin"
    assert admin.role is UserRole.ADMIN
    assert admin.hashed_password != "a-unique-long-admin-passphrase"
    assert await db_session.scalar(
        select(User.id).where(User.role == UserRole.ADMIN)
    ) == admin.id


@pytest.mark.asyncio
async def test_bootstrap_refuses_when_admin_already_exists(db_session):
    db_session.add(
        User(
            email="existing-admin@test.com",
            hashed_password="hash",
            full_name="Existing Admin",
            role=UserRole.ADMIN,
        )
    )
    await db_session.commit()

    with pytest.raises(ValueError, match="one-time only"):
        await create_initial_admin(
            db_session,
            email="another-admin@test.com",
            username="another-admin",
            password="another-unique-admin-passphrase",
            full_name="Second Admin",
        )


@pytest.mark.asyncio
async def test_bootstrap_rejects_weak_password(db_session):
    with pytest.raises(ValueError, match="at least 16 characters"):
        await create_initial_admin(
            db_session,
            email="admin@test.com",
            username="admin",
            password="ADMIN",
            full_name="Admin",
        )


@pytest.mark.asyncio
async def test_bootstrap_rejects_username_as_password(db_session):
    with pytest.raises(ValueError, match="differ from the username"):
        await create_initial_admin(
            db_session,
            email="admin@test.com",
            username="admin",
            password="admin",
            full_name="Admin",
        )
