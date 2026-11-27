import asyncio
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import hash_password
from app.core.admin_identity import validate_admin_password
import app.db.base
from app.db.session import engine
from app.models.user import User, UserRole


async def reset_admin_password(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> User:
    normalized_email = email.strip().lower()
    if "@" not in normalized_email or normalized_email.startswith("@") or normalized_email.endswith("@"):
        raise ValueError("A valid administrator email address is required.")

    user = await session.scalar(
        select(User).where(
            User.email == normalized_email,
            User.role == UserRole.ADMIN,
        )
    )
    if user is None:
        raise ValueError("No administrator account exists for that email address.")

    validate_admin_password(password, user.username)
    user.hashed_password = hash_password(password)
    await session.commit()
    return user


async def main() -> None:
    email = input("Administrator email: ").strip()
    password = getpass("New unique password (16+ characters): ")
    confirmation = getpass("Confirm new password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            await reset_admin_password(session, email=email, password=password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        await engine.dispose()

    print("Administrator password updated.")


if __name__ == "__main__":
    asyncio.run(main())
