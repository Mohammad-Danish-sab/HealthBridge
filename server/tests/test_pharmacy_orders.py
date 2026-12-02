from datetime import date, time

import pytest
from sqlalchemy import func, select

from app.api.deps import create_access_token
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import DoctorProfile
from app.models.medical_record import Prescription, PrescriptionItem
from app.models.pharmacy import Medicine, Order
from app.models.user import User, UserRole


async def _create_patient(db_session, email="pharmacy-patient@example.test"):
    patient = User(
        email=email,
        hashed_password="not-used",
        full_name="Pharmacy Patient",
        role=UserRole.PATIENT,
    )
    db_session.add(patient)
    await db_session.flush()
    return patient, {
        "Authorization": f"Bearer {create_access_token(patient.id)}"
    }


async def _create_admin(db_session):
    admin = User(
        email="pharmacy-admin@example.test",
        hashed_password="not-used",
        full_name="Pharmacy Admin",
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    await db_session.flush()
    return {
        "Authorization": f"Bearer {create_access_token(admin.id)}"
    }


async def _create_prescription(db_session, patient_id, suffix, medicine_name):
    doctor_user = User(
        email=f"prescription-doctor-{suffix}@example.test",
        hashed_password="not-used",
        full_name="Prescribing Doctor",
        role=UserRole.DOCTOR,
    )
    db_session.add(doctor_user)
    await db_session.flush()
    doctor = DoctorProfile(
        user_id=doctor_user.id,
        specialization="General Medicine",
        license_number=f"LICENSE-{suffix}",
        qualifications="MD",
    )
    db_session.add(doctor)
    await db_session.flush()
    appointment = Appointment(
        patient_id=patient_id,
        doctor_id=doctor.id,
        appointment_date=date.today(),
        start_time=time(10),
        end_time=time(10, 30),
        status=AppointmentStatus.COMPLETED,
    )
    db_session.add(appointment)
    await db_session.flush()
    prescription = Prescription(
        appointment_id=appointment.id,
        patient_id=patient_id,
        doctor_id=doctor.id,
        diagnosis="Test diagnosis",
    )
    db_session.add(prescription)
    await db_session.flush()
    db_session.add(
        PrescriptionItem(
            prescription_id=prescription.id,
            medicine_name=medicine_name,
            dosage="1 tablet",
            frequency="Daily",
            duration="7 days",
        )
    )
    await db_session.commit()
    return prescription.id


@pytest.mark.asyncio
async def test_order_atomically_reserves_stock_and_returns_updated_inventory(
    client, db_session
):
    patient, headers = await _create_patient(db_session)
    medicine = Medicine(
        name="Example Medicine",
        manufacturer="HealthBridge",
        unit_price=4.5,
        stock_quantity=5,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()

    response = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine.id, "quantity": 2}],
        },
    )

    assert response.status_code == 201
    assert response.json()["patient_id"] == patient.id
    assert response.json()["items"][0]["medicine"]["stock_quantity"] == 3
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine.id)
    ) == 3


@pytest.mark.asyncio
async def test_insufficient_stock_rolls_back_all_order_reservations(client, db_session):
    _, headers = await _create_patient(db_session)
    first_medicine = Medicine(
        name="First Medicine",
        manufacturer="HealthBridge",
        unit_price=2.0,
        stock_quantity=5,
        is_active=True,
    )
    second_medicine = Medicine(
        name="Second Medicine",
        manufacturer="HealthBridge",
        unit_price=3.0,
        stock_quantity=1,
        is_active=True,
    )
    db_session.add_all([first_medicine, second_medicine])
    await db_session.commit()
    first_medicine_id = first_medicine.id
    second_medicine_id = second_medicine.id

    response = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [
                {"medicine_id": first_medicine_id, "quantity": 3},
                {"medicine_id": second_medicine_id, "quantity": 2},
            ],
        },
    )

    assert response.status_code == 400
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == first_medicine_id)
    ) == 5
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == second_medicine_id)
    ) == 1
    assert await db_session.scalar(select(func.count(Order.id))) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "shipping_address",
    ["", "     ", "Short"],
)
async def test_order_rejects_missing_or_too_short_delivery_address(
    client, db_session, shipping_address
):
    _, headers = await _create_patient(db_session)
    medicine = Medicine(
        name="Address Test Medicine",
        manufacturer="HealthBridge",
        unit_price=2.0,
        stock_quantity=3,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()
    medicine_id = medicine.id

    response = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "shipping_address": shipping_address,
            "items": [{"medicine_id": medicine_id, "quantity": 1}],
        },
    )

    assert response.status_code == 422
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 3
    assert await db_session.scalar(select(func.count(Order.id))) == 0


@pytest.mark.asyncio
async def test_prescription_medicine_requires_a_matching_patient_prescription(
    client, db_session
):
    patient, headers = await _create_patient(db_session)
    prescription_id = await _create_prescription(
        db_session, patient.id, "mismatch", "Different Medicine"
    )
    medicine = Medicine(
        name="Prescription Medicine",
        manufacturer="HealthBridge",
        unit_price=8.0,
        stock_quantity=4,
        requires_prescription=True,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()
    medicine_id = medicine.id

    without_prescription = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 1}],
        },
    )
    mismatched_prescription = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "prescription_id": prescription_id,
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 1}],
        },
    )

    assert without_prescription.status_code == 400
    assert mismatched_prescription.status_code == 400
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 4
    assert await db_session.scalar(select(func.count(Order.id))) == 0


@pytest.mark.asyncio
async def test_order_rejects_another_patients_prescription(client, db_session):
    _, headers = await _create_patient(db_session)
    other_patient, _ = await _create_patient(
        db_session, email="other-patient@example.test"
    )
    prescription_id = await _create_prescription(
        db_session, other_patient.id, "foreign", "Prescription Medicine"
    )
    medicine = Medicine(
        name="Prescription Medicine",
        manufacturer="HealthBridge",
        unit_price=8.0,
        stock_quantity=4,
        requires_prescription=True,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()
    medicine_id = medicine.id

    response = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "prescription_id": prescription_id,
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 1}],
        },
    )

    assert response.status_code == 404
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 4
    assert await db_session.scalar(select(func.count(Order.id))) == 0


@pytest.mark.asyncio
async def test_patient_can_order_medicine_named_on_their_prescription(
    client, db_session
):
    patient, headers = await _create_patient(db_session)
    prescription_id = await _create_prescription(
        db_session, patient.id, "matching", "  Example Medicine "
    )
    medicine = Medicine(
        name="Example Medicine",
        manufacturer="HealthBridge",
        unit_price=4.5,
        stock_quantity=5,
        requires_prescription=True,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()
    medicine_id = medicine.id

    response = await client.post(
        "/api/v1/pharmacy/orders",
        headers=headers,
        json={
            "prescription_id": prescription_id,
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 2}],
        },
    )

    assert response.status_code == 201
    assert response.json()["prescription_id"] == prescription_id
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 3


@pytest.mark.asyncio
async def test_cancelling_order_restores_inventory_once(client, db_session):
    _, patient_headers = await _create_patient(db_session)
    admin_headers = await _create_admin(db_session)
    medicine = Medicine(
        name="Cancelable Medicine",
        manufacturer="HealthBridge",
        unit_price=5.0,
        stock_quantity=4,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()
    medicine_id = medicine.id

    placed = await client.post(
        "/api/v1/pharmacy/orders",
        headers=patient_headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 2}],
        },
    )
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 2

    processing = await client.patch(
        f"/api/v1/pharmacy/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "PROCESSING"},
    )
    assert processing.status_code == 200
    cancelled = await client.patch(
        f"/api/v1/pharmacy/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "CANCELLED"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 4

    repeated_cancellation = await client.patch(
        f"/api/v1/pharmacy/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "CANCELLED"},
    )
    assert repeated_cancellation.status_code == 409
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 4


@pytest.mark.asyncio
async def test_order_status_rejects_skipped_and_terminal_transitions(
    client, db_session
):
    _, patient_headers = await _create_patient(db_session)
    admin_headers = await _create_admin(db_session)
    medicine = Medicine(
        name="Tracked Medicine",
        manufacturer="HealthBridge",
        unit_price=5.0,
        stock_quantity=4,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.commit()
    medicine_id = medicine.id

    placed = await client.post(
        "/api/v1/pharmacy/orders",
        headers=patient_headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 1}],
        },
    )
    assert placed.status_code == 201
    order_id = placed.json()["id"]

    skipped_status = await client.patch(
        f"/api/v1/pharmacy/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "DELIVERED"},
    )
    assert skipped_status.status_code == 409

    for next_status in ("PROCESSING", "DISPATCHED", "DELIVERED"):
        response = await client.patch(
            f"/api/v1/pharmacy/orders/{order_id}/status",
            headers=admin_headers,
            json={"status": next_status},
        )
        assert response.status_code == 200
        assert response.json()["status"] == next_status

    cancellation_after_delivery = await client.patch(
        f"/api/v1/pharmacy/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "CANCELLED"},
    )
    assert cancellation_after_delivery.status_code == 409
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 3
