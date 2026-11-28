import hashlib
import logging
import secrets
from typing import Annotated
from datetime import timedelta
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import create_access_token, get_current_user, hash_password, verify_password
from app.core.admin_identity import validate_admin_password
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.time import utc_now
from app.db.session import get_db
from app.models.user import AccountActionToken, User, UserRole
from app.schemas.auth import (
    EmailActionRequest,
    LoginRequest,
    PasswordResetRequest,
    TokenActionRequest,
    TokenResponse,
)
from app.schemas.user import UserCreate, UserResponse
from app.services.email import EmailDeliveryError, send_email, smtp_is_configured


router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)

EMAIL_VERIFICATION = "email_verification"
PASSWORD_RESET = "password_reset"
EMAIL_VERIFICATION_LIFETIME = timedelta(hours=24)
PASSWORD_RESET_LIFETIME = timedelta(minutes=30)


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    return normalized


async def _issue_action_token(
    db: AsyncSession,
    user: User,
    purpose: str,
    lifetime: timedelta,
) -> str:
    now = utc_now()
    await db.execute(
        update(AccountActionToken)
        .where(
            AccountActionToken.user_id == user.id,
            AccountActionToken.purpose == purpose,
            AccountActionToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    db.add(
        AccountActionToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            expires_at=now + lifetime,
        )
    )
    return raw_token


async def _send_action_email(user: User, purpose: str, raw_token: str) -> None:
    action = (
        ("verify-email", "Verify your HealthBridge email")
        if purpose == EMAIL_VERIFICATION
        else ("reset-password", "Reset your HealthBridge password")
    )
    path, subject = action
    query = urlencode({"token": raw_token})
    link = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/{path}?{query}"
    if purpose == EMAIL_VERIFICATION:
        body = (
            f"Hello {user.full_name},\n\n"
            "Verify your HealthBridge email address using this link:\n"
            f"{link}\n\nThis link expires in 24 hours. If you did not create "
            "this account, you can ignore this message."
        )
    else:
        body = (
            f"Hello {user.full_name},\n\n"
            "Reset your HealthBridge password using this link:\n"
            f"{link}\n\nThis link expires in 30 minutes. If you did not request "
            "a password reset, you can ignore this message."
        )
    await send_email(user.email, subject, body)


async def _consume_action_token(
    db: AsyncSession,
    raw_token: str,
    purpose: str,
) -> User | None:
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    token = await db.scalar(
        select(AccountActionToken).where(
            AccountActionToken.token_hash == token_hash,
            AccountActionToken.purpose == purpose,
            AccountActionToken.consumed_at.is_(None),
        )
    )
    if token is None:
        return None

    now = utc_now()
    expires_at = token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at <= now:
        return None

    consumed = await db.execute(
        update(AccountActionToken)
        .where(
            AccountActionToken.id == token.id,
            AccountActionToken.consumed_at.is_(None),
            AccountActionToken.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount != 1:
        return None
    token.consumed_at = now
    return await db.get(User, token.user_id)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/hour")
async def register(
    request: Request,
    user_in: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    email = _normalize_email(user_in.email)
    if user_in.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be created through public registration.",
        )
    if not smtp_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured. Registration is temporarily unavailable.",
        )

    existing = await db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=email,
        full_name=user_in.full_name.strip(),
        hashed_password=hash_password(user_in.password),
        role=user_in.role,
        email_verified=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = await _issue_action_token(
        db,
        user,
        EMAIL_VERIFICATION,
        EMAIL_VERIFICATION_LIFETIME,
    )
    await db.commit()
    try:
        await _send_action_email(user, EMAIL_VERIFICATION, token)
    except EmailDeliveryError as exc:
        logger.exception("Verification email delivery failed for user_id=%s", user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Your account was created, but the verification email could not be sent. "
                "Use the resend verification option or contact support."
            ),
        ) from exc
    return user


@router.post("/verify-email")
@limiter.limit("10/minute")
async def verify_email(
    request: Request,
    payload: TokenActionRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    user = await _consume_action_token(db, payload.token, EMAIL_VERIFICATION)
    if user is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This verification link is invalid, expired, or already used.",
        )
    user.email_verified = True
    await db.commit()
    return {"message": "Email verified. You can now sign in."}


@router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("3/hour")
async def resend_verification(
    request: Request,
    payload: EmailActionRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    if not smtp_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured. Please contact support.",
        )
    email = _normalize_email(payload.email)
    user = await db.scalar(select(User).where(User.email == email))
    if user is not None and not user.email_verified and user.is_active:
        token = await _issue_action_token(
            db,
            user,
            EMAIL_VERIFICATION,
            EMAIL_VERIFICATION_LIFETIME,
        )
        await db.commit()
        try:
            await _send_action_email(user, EMAIL_VERIFICATION, token)
        except EmailDeliveryError:
            logger.exception("Verification email delivery failed for user_id=%s", user.id)
    return {"message": "If the account needs verification, an email will be sent."}


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("3/hour")
async def forgot_password(
    request: Request,
    payload: EmailActionRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    if not smtp_is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured. Please contact support.",
        )
    email = _normalize_email(payload.email)
    user = await db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is not None:
        token = await _issue_action_token(
            db,
            user,
            PASSWORD_RESET,
            PASSWORD_RESET_LIFETIME,
        )
        await db.commit()
        try:
            await _send_action_email(user, PASSWORD_RESET, token)
        except EmailDeliveryError:
            logger.exception("Password reset email delivery failed for user_id=%s", user.id)
    return {"message": "If an active account exists for that email, a reset link will be sent."}


@router.post("/reset-password")
@limiter.limit("5/hour")
async def reset_password(
    request: Request,
    payload: PasswordResetRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    user = await _consume_action_token(db, payload.token, PASSWORD_RESET)
    if user is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid, expired, or already used.",
        )
    if user.role == UserRole.ADMIN:
        try:
            validate_admin_password(payload.password, user.username)
        except ValueError as exc:
            await db.rollback()
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    user.hashed_password = hash_password(payload.password)
    now = utc_now()
    await db.execute(
        update(AccountActionToken)
        .where(
            AccountActionToken.user_id == user.id,
            AccountActionToken.purpose == PASSWORD_RESET,
            AccountActionToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return {"message": "Password reset successfully. You can now sign in."}


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        payload = await request.json()
        credentials = LoginRequest(
            identifier=(
                payload.get("identifier")
                or payload.get("email")
                or payload.get("username", "")
            ),
            password=payload.get("password", ""),
        )
    else:
        form = await request.form()
        credentials = LoginRequest(
            identifier=str(
                form.get("identifier")
                or form.get("email")
                or form.get("username")
                or ""
            ),
            password=str(form.get("password") or ""),
        )
    identifier = credentials.identifier.strip().lower()
    user = await db.scalar(
        select(User).where(
            or_(User.email == identifier, User.username == identifier)
        )
    )
    if user is None or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified. Check your email or request a new verification link.",
        )

    return TokenResponse(access_token=create_access_token(user.id), user=user)


@router.get("/me", response_model=UserResponse)
async def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    return current_user
