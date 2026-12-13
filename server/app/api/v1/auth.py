from typing import Annotated
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import limiter
from app.api.deps import create_access_token, get_current_user, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.health_profile import HealthProfile
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate, UserResponse
from app.services.health_profile import generate_health_id


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_in: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    email = user_in.email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    if user_in.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be created through public registration.",
        )

    existing = await db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = User(
        email=email,
        full_name=user_in.full_name.strip(),
        hashed_password=hash_password(user_in.password),
        role=user_in.role,
    )
    db.add(user)
    await db.flush()
    if user.role == UserRole.PATIENT:
        db.add(
            HealthProfile(
                user_id=user.id,
                health_id=generate_health_id(),
            )
        )
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            payload = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A valid JSON login request is required.",
            )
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
            or_(
                User.email == identifier,
                (User.username == identifier) & (User.role == UserRole.ADMIN),
            )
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

    return TokenResponse(access_token=create_access_token(user.id), user=user)


@router.get("/me", response_model=UserResponse)
async def read_current_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    return current_user
