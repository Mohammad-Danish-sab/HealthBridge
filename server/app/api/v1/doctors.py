from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import RoleChecker, get_current_user
from app.db.session import get_db
from app.models.doctor import DoctorAvailability, DoctorProfile
from app.models.user import User, UserRole
from app.schemas.doctor import AvailabilityItem, DoctorProfileCreate, DoctorProfileResponse
from app.services.audit import log_action


router = APIRouter(prefix="/doctors", tags=["Doctors"])
_doctor_only = RoleChecker([UserRole.DOCTOR])
_admin_only = RoleChecker([UserRole.ADMIN])


@router.get("/search", response_model=list[DoctorProfileResponse])
async def search_doctors(
    specialization: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[DoctorProfile]:
    query = (
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .join(User, DoctorProfile.user_id == User.id)
        .where(DoctorProfile.is_approved.is_(True))
        .where(User.is_active.is_(True))
        .order_by(DoctorProfile.id)
    )
    if specialization:
        query = query.where(DoctorProfile.specialization.ilike(f"%{specialization}%"))
    result = await db.scalars(query)
    return list(result.all())


@router.get("/", response_model=list[DoctorProfileResponse])
async def list_doctors(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DoctorProfile]:
    result = await db.scalars(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .join(User, DoctorProfile.user_id == User.id)
        .where(DoctorProfile.is_approved.is_(True))
        .where(User.is_active.is_(True))
        .order_by(DoctorProfile.id)
    )
    return list(result.all())


@router.get("/me", response_model=DoctorProfileResponse)
async def read_my_profile(
    current_user: Annotated[User, Depends(_doctor_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfile:
    profile = await db.scalar(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .where(DoctorProfile.user_id == current_user.id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    return profile


@router.post(
    "/me",
    response_model=DoctorProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_my_profile(
    profile_in: DoctorProfileCreate,
    current_user: Annotated[User, Depends(_doctor_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfile:
    existing = await db.scalar(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="A doctor profile already exists.")
    profile_data = profile_in.model_dump()
    if not profile_data.get("license_number"):
        profile_data["license_number"] = f"TEMP-{current_user.id}"
    profile = DoctorProfile(user_id=current_user.id, **profile_data)
    db.add(profile)
    await db.commit()
    result = await db.scalar(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .where(DoctorProfile.id == profile.id)
    )
    if result is None:
        raise HTTPException(status_code=500, detail="The doctor profile could not be loaded.")
    return result


@router.post("/profile", response_model=DoctorProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_profile_alias(
    profile_in: DoctorProfileCreate,
    current_user: Annotated[User, Depends(_doctor_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfile:
    return await create_my_profile(profile_in, current_user, db)


@router.patch("/{doctor_id}/verify", response_model=DoctorProfileResponse)
async def verify_doctor(
    doctor_id: int,
    current_user: Annotated[User, Depends(_admin_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DoctorProfile:
    profile = await db.scalar(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .where(DoctorProfile.id == doctor_id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    profile.is_approved = True
    await db.commit()
    await log_action(
        db,
        current_user.id,
        "VERIFY_DOCTOR",
        "DoctorProfile",
        profile.id,
        "Approved doctor credentials",
    )
    result = await db.scalar(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .where(DoctorProfile.id == doctor_id)
    )
    if result is None:
        raise HTTPException(status_code=500, detail="The doctor profile could not be loaded.")
    return result


@router.put("/me/availability", response_model=list[AvailabilityItem])
async def replace_my_availability(
    items: list[AvailabilityItem],
    current_user: Annotated[User, Depends(_doctor_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AvailabilityItem]:
    windows_by_day: dict[DayOfWeek, list[AvailabilityItem]] = {}
    for item in items:
        windows_by_day.setdefault(item.day_of_week, []).append(item)
    for windows in windows_by_day.values():
        windows.sort(key=lambda item: item.start_time)
        if any(
            current.start_time < previous.end_time
            for previous, current in zip(windows, windows[1:])
        ):
            raise HTTPException(
                status_code=422,
                detail="Availability windows on the same day cannot overlap.",
            )

    profile = await db.scalar(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Create a doctor profile first.")

    existing = await db.scalars(
        select(DoctorAvailability).where(DoctorAvailability.doctor_id == profile.id)
    )
    for availability in existing.all():
        await db.delete(availability)
    db.add_all(
        [
            DoctorAvailability(doctor_id=profile.id, **item.model_dump())
            for item in items
        ]
    )
    await db.commit()
    result = await db.scalars(
        select(DoctorAvailability)
        .where(DoctorAvailability.doctor_id == profile.id)
        .order_by(DoctorAvailability.day_of_week, DoctorAvailability.start_time)
    )
    return list(result.all())


@router.post("/availability", response_model=list[AvailabilityItem])
async def replace_availability_alias(
    items: list[AvailabilityItem],
    current_user: Annotated[User, Depends(_doctor_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AvailabilityItem]:
    return await replace_my_availability(items, current_user, db)


@router.get("/me/availability", response_model=list[AvailabilityItem])
async def read_my_availability(
    current_user: Annotated[User, Depends(_doctor_only)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DoctorAvailability]:
    profile = await db.scalar(
        select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Create a doctor profile first.")

    result = await db.scalars(
        select(DoctorAvailability)
        .where(DoctorAvailability.doctor_id == profile.id)
        .order_by(DoctorAvailability.day_of_week, DoctorAvailability.start_time)
    )
    return list(result.all())


@router.get("/{doctor_id}", response_model=DoctorProfileResponse)
async def read_doctor(
    doctor_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> DoctorProfile:
    profile = await db.scalar(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .where(
            DoctorProfile.id == doctor_id,
            DoctorProfile.is_approved.is_(True),
            User.is_active.is_(True),
        )
        .join(User, DoctorProfile.user_id == User.id)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    return profile
