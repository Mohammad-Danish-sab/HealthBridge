from datetime import date, time, timedelta

import pytest
from sqlalchemy import func, select

from app.api.deps import create_access_token
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import DoctorProfile
from app.models.medical_record import Prescription, PrescriptionItem
from app.models.pharmacy import Medicine, MedicineBatch, Order, OrderItemBatch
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


async def _add_medicine(db_session, medicine):
    db_session.add(medicine)
    await db_session.flush()
    db_session.add(
        MedicineBatch(
            medicine_id=medicine.id,
            batch_number="TEST-BATCH",
            manufacturing_date=date.today() - timedelta(days=30),
            expiry_date=date.today() + timedelta(days=365),
            quantity=medicine.stock_quantity,
        )
    )
    await db_session.commit()
    return medicine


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
    await _add_medicine(db_session, medicine)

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
    await _add_medicine(db_session, first_medicine)
    await _add_medicine(db_session, second_medicine)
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
    await _add_medicine(db_session, medicine)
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
    await _add_medicine(db_session, medicine)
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
    await _add_medicine(db_session, medicine)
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
    await _add_medicine(db_session, medicine)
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
    await _add_medicine(db_session, medicine)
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
async def test_order_uses_unexpired_batches_and_cancellation_restores_allocations(
    client, db_session
):
    _, patient_headers = await _create_patient(db_session)
    admin_headers = await _create_admin(db_session)
    today = date.today()
    medicine = Medicine(
        name="Batch Tracked Medicine",
        manufacturer="HealthBridge",
        unit_price=5.0,
        stock_quantity=9,
        is_active=True,
    )
    db_session.add(medicine)
    await db_session.flush()
    batches = [
        MedicineBatch(
            medicine_id=medicine.id,
            batch_number="EARLY",
            manufacturing_date=today - timedelta(days=90),
            expiry_date=today + timedelta(days=20),
            quantity=2,
        ),
        MedicineBatch(
            medicine_id=medicine.id,
            batch_number="LATE",
            manufacturing_date=today - timedelta(days=60),
            expiry_date=today + timedelta(days=100),
            quantity=3,
        ),
        MedicineBatch(
            medicine_id=medicine.id,
            batch_number="EXPIRED",
            manufacturing_date=today - timedelta(days=120),
            expiry_date=today - timedelta(days=1),
            quantity=4,
        ),
    ]
    db_session.add_all(batches)
    await db_session.commit()
    medicine_id = medicine.id

    unavailable = await client.post(
        "/api/v1/pharmacy/orders",
        headers=patient_headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 6}],
        },
    )
    assert unavailable.status_code == 400
    assert "Available: 5" in unavailable.json()["detail"]

    placed = await client.post(
        "/api/v1/pharmacy/orders",
        headers=patient_headers,
        json={
            "shipping_address": "10 Example Street",
            "items": [{"medicine_id": medicine_id, "quantity": 3}],
        },
    )
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    order_item_id = placed.json()["items"][0]["id"]
    allocations = await db_session.scalars(
        select(OrderItemBatch)
        .where(OrderItemBatch.order_item_id == order_item_id)
        .order_by(OrderItemBatch.batch_id)
    )
    assert [allocation.quantity for allocation in allocations.all()] == [2, 1]
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 6
    assert await db_session.scalar(
        select(MedicineBatch.quantity).where(MedicineBatch.batch_number == "EARLY")
    ) == 0
    assert await db_session.scalar(
        select(MedicineBatch.quantity).where(MedicineBatch.batch_number == "LATE")
    ) == 2

    cancelled = await client.patch(
        f"/api/v1/pharmacy/orders/{order_id}/status",
        headers=admin_headers,
        json={"status": "CANCELLED"},
    )
    assert cancelled.status_code == 200
    assert await db_session.scalar(
        select(Medicine.stock_quantity).where(Medicine.id == medicine_id)
    ) == 9
    assert await db_session.scalar(
        select(MedicineBatch.quantity).where(MedicineBatch.batch_number == "EARLY")
    ) == 2
    assert await db_session.scalar(
        select(MedicineBatch.quantity).where(MedicineBatch.batch_number == "LATE")
    ) == 3


@pytest.mark.asyncio
async def test_admin_can_create_medicine_search_by_barcode_and_add_batches(
    client, db_session
):
    admin_headers = await _create_admin(db_session)
    today = date.today()
    response = await client.post(
        "/api/v1/pharmacy/medicines",
        headers=admin_headers,
        json={
            "name": "Barcode Medicine",
            "barcode": "0001234567890",
            "manufacturer": "HealthBridge Labs",
            "composition": "Active ingredient 250 mg",
            "description": "Film-coated tablet",
            "unit_price": 4.5,
            "requires_prescription": False,
            "initial_batch": {
                "batch_number": "LOT-001",
                "manufacturing_date": (today - timedelta(days=30)).isoformat(),
                "expiry_date": (today + timedelta(days=365)).isoformat(),
                "quantity": 5,
            },
        },
    )

    assert response.status_code == 201
    medicine_id = response.json()["id"]
    assert response.json()["barcode"] == "0001234567890"
    assert response.json()["composition"] == "Active ingredient 250 mg"
    assert response.json()["stock_quantity"] == 5
    assert response.json()["available_quantity"] == 5

    search = await client.get(
        "/api/v1/pharmacy/medicines",
        params={"search": "0001234567890"},
    )
    assert search.status_code == 200
    assert [medicine["id"] for medicine in search.json()] == [medicine_id]

    second_batch = await client.post(
        f"/api/v1/pharmacy/medicines/{medicine_id}/batches",
        headers=admin_headers,
        json={
            "batch_number": "LOT-002",
            "manufacturing_date": (today - timedelta(days=10)).isoformat(),
            "expiry_date": (today + timedelta(days=400)).isoformat(),
            "quantity": 3,
        },
    )
    assert second_batch.status_code == 201

    inventory = await client.get(
        "/api/v1/pharmacy/medicines",
        params={"search": "Barcode Medicine"},
    )
    assert inventory.json()[0]["stock_quantity"] == 8
    assert inventory.json()[0]["available_quantity"] == 8

    batches = await client.get(
        f"/api/v1/pharmacy/medicines/{medicine_id}/batches",
        headers=admin_headers,
    )
    assert batches.status_code == 200
    assert len(batches.json()) == 2

    duplicate_barcode = await client.post(
        "/api/v1/pharmacy/medicines",
        headers=admin_headers,
        json={
            "name": "Duplicate Barcode Medicine",
            "barcode": "0001234567890",
            "manufacturer": "Another Manufacturer",
            "composition": "Another ingredient",
            "unit_price": 4.5,
            "initial_batch": {
                "manufacturing_date": today.isoformat(),
                "expiry_date": (today + timedelta(days=365)).isoformat(),
                "quantity": 1,
            },
        },
    )
    assert duplicate_barcode.status_code == 409


@pytest.mark.asyncio
async def test_legacy_batch_becomes_sellable_after_admin_records_dates(
    client, db_session
):
    admin_headers = await _create_admin(db_session)
    today = date.today()
    medicine = Medicine(
        name="Legacy Batch Medicine",
        manufacturer="HealthBridge",
        unit_price=3.0,
        stock_quantity=4,
    )
    db_session.add(medicine)
    await db_session.flush()
    batch = MedicineBatch(
        medicine_id=medicine.id,
        batch_number=f"LEGACY-{medicine.id}",
        quantity=4,
    )
    db_session.add(batch)
    await db_session.commit()
    medicine_id = medicine.id
    batch_id = batch.id

    before_update = await client.get(
        "/api/v1/pharmacy/medicines",
        params={"search": "Legacy Batch Medicine"},
    )
    assert before_update.status_code == 200
    assert before_update.json()[0]["stock_quantity"] == 4
    assert before_update.json()[0]["available_quantity"] == 0

    update_response = await client.patch(
        f"/api/v1/pharmacy/medicines/{medicine_id}/batches/{batch_id}",
        headers=admin_headers,
        json={
            "manufacturing_date": (today - timedelta(days=30)).isoformat(),
            "expiry_date": (today + timedelta(days=180)).isoformat(),
        },
    )
    assert update_response.status_code == 200

    after_update = await client.get(
        "/api/v1/pharmacy/medicines",
        params={"search": "Legacy Batch Medicine"},
    )
    assert after_update.json()[0]["available_quantity"] == 4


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
    await _add_medicine(db_session, medicine)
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
