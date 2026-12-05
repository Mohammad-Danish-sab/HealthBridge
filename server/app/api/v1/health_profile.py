import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import RoleChecker
from app.db.session import get_db
from app.models.health_profile import HealthProfile
from app.models.user import User, UserRole
from app.schemas.health_profile import HealthProfileResponse, HealthProfileUpdate
from app.services.health_profile import generate_health_id


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health-profile", tags=["Digital Health Profile"])
allow_patient = RoleChecker([UserRole.PATIENT])


async def _get_or_create_profile(
    db: AsyncSession,
    current_user: User,
) -> HealthProfile:
    profile = await db.scalar(
        select(HealthProfile).where(HealthProfile.user_id == current_user.id)
    )
    if profile is not None:
        return profile

    profile = HealthProfile(
        user_id=current_user.id,
        health_id=generate_health_id(),
    )
    db.add(profile)
    try:
        await db.commit()
        await db.refresh(profile)
        return profile
    except IntegrityError:
        await db.rollback()
        profile = await db.scalar(
            select(HealthProfile).where(HealthProfile.user_id == current_user.id)
        )
        if profile is not None:
            return profile
        logger.exception("Unable to create a unique digital health profile.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create your health profile. Please try again.",
        )


def _profile_response(profile: HealthProfile, user: User) -> dict:
    return {
        "health_id": profile.health_id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": profile.phone,
        "date_of_birth": profile.date_of_birth,
        "gender": profile.gender,
        "blood_group": profile.blood_group,
        "emergency_contact_name": profile.emergency_contact_name,
        "emergency_contact_phone": profile.emergency_contact_phone,
        "allergies": profile.allergies,
        "conditions": profile.conditions,
        "medications": profile.medications,
        "medical_history": profile.medical_history,
        "family_history": profile.family_history,
        "updated_at": profile.updated_at,
    }


@router.get("/me", response_model=HealthProfileResponse)
async def get_my_health_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    profile = await _get_or_create_profile(db, current_user)
    return _profile_response(profile, current_user)


@router.patch("/me", response_model=HealthProfileResponse)
async def update_my_health_profile(
    profile_in: HealthProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient),
):
    profile = await _get_or_create_profile(db, current_user)
    for field, value in profile_in.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    await db.commit()
    await db.refresh(profile)
    return _profile_response(profile, current_user)
