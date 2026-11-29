import pytest
from sqlalchemy import func, select

from app.api.deps import create_access_token
from app.models.pharmacy import Medicine, Order
from app.models.user import User, UserRole


async def _create_patient(db_session):
    patient = User(
        email="pharmacy-patient@example.test",
        hashed_password="not-used",
        full_name="Pharmacy Patient",
        role=UserRole.PATIENT,
    )
    db_session.add(patient)
    await db_session.flush()
    return patient, {
        "Authorization": f"Bearer {create_access_token(patient.id)}"
    }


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
