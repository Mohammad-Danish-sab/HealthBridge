from typing import List
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, select
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.doctor import DoctorProfile
from app.models.appointment import Appointment, AppointmentStatus
from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentResponse,
    AppointmentStatusUpdate,
    TimeSlot
)
from app.services.appointment_service import get_available_slots
from app.services.notification_service import create_notification
from app.services.whatsapp_service import send_appointment_whatsapp
from app.core.config import settings
from app.api.deps import get_current_user, RoleChecker

router = APIRouter(prefix="/appointments", tags=["Appointments"])

allow_patient = RoleChecker([UserRole.PATIENT])
allow_doctor = RoleChecker([UserRole.DOCTOR])
allow_all = RoleChecker([UserRole.PATIENT, UserRole.DOCTOR, UserRole.ADMIN])

@router.get("/slots", response_model=List[TimeSlot])
async def list_available_slots(
    doctor_id: int,
    target_date: date = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    doctor = await db.scalar(
        select(DoctorProfile.id)
        .join(User, DoctorProfile.user_id == User.id)
        .where(
            DoctorProfile.id == doctor_id,
            DoctorProfile.is_approved.is_(True),
            User.is_active.is_(True),
        )
    )
    if doctor is None:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")
    return await get_available_slots(db, doctor_id, target_date)

@router.post("/book", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
async def book_appointment(
    booking_in: AppointmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_patient)
):
    # Verify doctor existence
    doctor = await db.scalar(
        select(DoctorProfile)
        .options(selectinload(DoctorProfile.user))
        .join(User, DoctorProfile.user_id == User.id)
        .where(
            DoctorProfile.id == booking_in.doctor_id,
            DoctorProfile.is_approved.is_(True),
            User.is_active.is_(True),
        )
    )
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor profile not found.")

    # Check collision
    if booking_in.end_time <= booking_in.start_time:
        raise HTTPException(status_code=422, detail="end_time must be later than start_time.")

    available_slots = await get_available_slots(
        db,
        booking_in.doctor_id,
        booking_in.appointment_date,
    )
    if not any(
        slot.is_available
        and slot.start_time == booking_in.start_time
        and slot.end_time == booking_in.end_time
        for slot in available_slots
    ):
        raise HTTPException(status_code=400, detail="The requested time is not an available slot.")

    collision_res = await db.execute(
        select(Appointment).where(
            and_(
                Appointment.doctor_id == booking_in.doctor_id,
                Appointment.appointment_date == booking_in.appointment_date,
                Appointment.start_time == booking_in.start_time,
                Appointment.status.in_([AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED])
            )
        )
    )
    if collision_res.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This slot has already been booked. Please choose another time."
        )

    appointment = Appointment(
        patient_id=current_user.id,
        doctor_id=booking_in.doctor_id,
        appointment_date=booking_in.appointment_date,
        start_time=booking_in.start_time,
        end_time=booking_in.end_time,
        reason=booking_in.reason,
        status=AppointmentStatus.PENDING
    )
    db.add(appointment)
    await db.commit()
    await db.refresh(appointment)

    # Re-query with eager relationships
    result = await db.execute(
        select(Appointment)
        .options(
            selectinload(Appointment.patient),
            selectinload(Appointment.doctor).selectinload(DoctorProfile.user),
        )
        .where(Appointment.id == appointment.id)
    )
    appointment = result.scalars().first()
    await create_notification(
        db,
        doctor.user_id,
        "New appointment request",
        f"{current_user.full_name} requested an appointment for {booking_in.appointment_date}.",
        "/doctor/appointments",
    )
    await send_appointment_whatsapp(
        db,
        user_id=current_user.id,
        template_name=settings.WHATSAPP_APPOINTMENT_TEMPLATE_NAME,
        parameters=[
            current_user.full_name,
            str(appointment.id),
            doctor.user.full_name,
            doctor.specialization,
            str(appointment.appointment_date),
            appointment.start_time.strftime("%H:%M"),
        ],
    )
    return appointment

@router.get("/my-appointments", response_model=List[AppointmentResponse])
async def get_my_appointments(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_all)
):
    query = select(Appointment).options(
        selectinload(Appointment.patient),
        selectinload(Appointment.doctor).selectinload(DoctorProfile.user),
    )

    if current_user.role == UserRole.PATIENT:
        query = query.where(Appointment.patient_id == current_user.id)
    elif current_user.role == UserRole.DOCTOR:
        doc_res = await db.execute(select(DoctorProfile).where(DoctorProfile.user_id == current_user.id))
        doctor = doc_res.scalars().first()
        if not doctor:
            return []
        query = query.where(Appointment.doctor_id == doctor.id)

    query = query.order_by(Appointment.appointment_date.desc(), Appointment.start_time.desc())
    result = await db.execute(query)
    return result.scalars().all()

@router.patch("/{appointment_id}/status", response_model=AppointmentResponse)
async def update_appointment_status(
    appointment_id: int,
    status_in: AppointmentStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(allow_all)
):
    result = await db.execute(select(Appointment).where(Appointment.id == appointment_id))
    appointment = result.scalars().first()
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if current_user.role == UserRole.PATIENT:
        if appointment.patient_id != current_user.id:
            raise HTTPException(status_code=403, detail="Access denied.")
        if status_in.status != AppointmentStatus.CANCELLED:
            raise HTTPException(status_code=403, detail="Patients may only cancel appointments.")
    elif current_user.role == UserRole.DOCTOR:
        doctor = await db.scalar(
            select(DoctorProfile).where(DoctorProfile.user_id == current_user.id)
        )
        if doctor is None or appointment.doctor_id != doctor.id:
            raise HTTPException(status_code=403, detail="Access denied.")

    appointment.status = status_in.status
    if status_in.cancellation_reason:
        appointment.cancellation_reason = status_in.cancellation_reason

    await db.commit()
    result = await db.execute(
        select(Appointment)
        .options(
            selectinload(Appointment.patient),
            selectinload(Appointment.doctor).selectinload(DoctorProfile.user),
        )
        .where(Appointment.id == appointment.id)
    )
    updated_appointment = result.scalars().first()
    if current_user.role == UserRole.PATIENT:
        recipient_id = updated_appointment.doctor.user_id
    else:
        recipient_id = updated_appointment.patient_id
    await create_notification(
        db,
        recipient_id,
        "Appointment updated",
        f"Appointment #{updated_appointment.id} is now {updated_appointment.status.value.lower()}.",
        "/appointments" if current_user.role == UserRole.DOCTOR else "/doctor/appointments",
    )
    await send_appointment_whatsapp(
        db,
        user_id=updated_appointment.patient_id,
        template_name=settings.WHATSAPP_APPOINTMENT_STATUS_TEMPLATE_NAME,
        parameters=[
            updated_appointment.patient.full_name,
            str(updated_appointment.id),
            updated_appointment.status.value,
            str(updated_appointment.appointment_date),
            updated_appointment.start_time.strftime("%H:%M"),
        ],
    )
    return updated_appointment