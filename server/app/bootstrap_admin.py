import asyncio
from getpass import getpass
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import hash_password
from app.core.admin_identity import (
    normalize_admin_username,
    suggest_admin_username,
    validate_admin_password,
)
import app.db.base
from app.db.session import engine
from app.models.user import User, UserRole


SERVER_ROOT = Path(__file__).resolve().parents[1]


class BootstrapSettings(BaseSettings):
    ADMIN_BOOTSTRAP_EMAIL: str = ""
    ADMIN_BOOTSTRAP_USERNAME: str = ""
    ADMIN_BOOTSTRAP_FULL_NAME: str = ""

    model_config = SettingsConfigDict(
        env_file=SERVER_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


async def create_initial_admin(
    session: AsyncSession,
    *,
    email: str,
    username: str,
    password: str,
    full_name: str,
) -> User:
    normalized_email = email.strip().lower()
    normalized_username = normalize_admin_username(username)
    normalized_name = full_name.strip()
    if "@" not in normalized_email or normalized_email.startswith("@") or normalized_email.endswith("@"):
        raise ValueError("ADMIN_BOOTSTRAP_EMAIL must be a valid email address.")
    validate_admin_password(password, normalized_username)
    if not normalized_name:
        raise ValueError("ADMIN_BOOTSTRAP_FULL_NAME is required.")

    admin_exists = await session.scalar(
        select(User.id).where(User.role == UserRole.ADMIN).limit(1)
    )
    if admin_exists is not None:
        raise ValueError("An admin account already exists; bootstrap is one-time only.")

    email_exists = await session.scalar(
        select(User.id).where(User.email == normalized_email)
    )
    if email_exists is not None:
        raise ValueError("The bootstrap email already belongs to an account.")

    username_exists = await session.scalar(
        select(User.id).where(User.username == normalized_username)
    )
    if username_exists is not None:
        raise ValueError("The bootstrap username is already in use.")

    admin = User(
        email=normalized_email,
        username=normalized_username,
        hashed_password=hash_password(password),
        full_name=normalized_name,
        role=UserRole.ADMIN,
    )
    session.add(admin)
    await session.commit()
    await session.refresh(admin)
    return admin


async def main() -> None:
    bootstrap_settings = BootstrapSettings()
    email = (
        input(
            f"Administrator email [{bootstrap_settings.ADMIN_BOOTSTRAP_EMAIL}]: "
        ).strip()
        or bootstrap_settings.ADMIN_BOOTSTRAP_EMAIL
    )
    suggested_username = suggest_admin_username(email)
    configured_username = bootstrap_settings.ADMIN_BOOTSTRAP_USERNAME
    try:
        default_username = normalize_admin_username(configured_username)
    except ValueError:
        default_username = suggested_username
    username = (
        input(
            f"Admin username (not email; letters, numbers, . _ -) [{default_username}]: "
        ).strip()
        or default_username
    )
    full_name = (
        input(
            f"Administrator full name [{bootstrap_settings.ADMIN_BOOTSTRAP_FULL_NAME}]: "
        ).strip()
        or bootstrap_settings.ADMIN_BOOTSTRAP_FULL_NAME
    )
    password = getpass("New unique password (16+ characters): ")
    if password != getpass("Confirm new password: "):
        raise SystemExit("Passwords do not match.")

    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            admin = await create_initial_admin(
                session,
                email=email,
                username=username,
                password=password,
                full_name=full_name,
            )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        await engine.dispose()

    print(f"Created administrator account: {admin.username} ({admin.email})")


if __name__ == "__main__":
    asyncio.run(main())
