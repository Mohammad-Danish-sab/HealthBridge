import pytest

from app.api.deps import create_access_token
from app.models.health_profile import HealthProfile
from app.models.user import User, UserRole
from sqlalchemy import select


@pytest.mark.asyncio
async def test_patient_health_profile_has_unique_id_and_private_editable_details(
    client, db_session
):
    patient = User(
        email="health-profile@example.test",
        hashed_password="unused",
        full_name="Health Profile Patient",
        role=UserRole.PATIENT,
    )
    other_patient = User(
        email="other-health-profile@example.test",
        hashed_password="unused",
        full_name="Another Patient",
        role=UserRole.PATIENT,
    )
    doctor = User(
        email="health-profile-doctor@example.test",
        hashed_password="unused",
        full_name="Profile Doctor",
        role=UserRole.DOCTOR,
    )
    db_session.add_all([patient, other_patient, doctor])
    await db_session.commit()
    await db_session.refresh(patient)
    await db_session.refresh(other_patient)
    await db_session.refresh(doctor)
    patient_headers = {
        "Authorization": f"Bearer {create_access_token(patient.id)}"
    }
    other_headers = {
        "Authorization": f"Bearer {create_access_token(other_patient.id)}"
    }
    doctor_headers = {
        "Authorization": f"Bearer {create_access_token(doctor.id)}"
    }

    profile = await client.get(
        "/api/v1/health-profile/me", headers=patient_headers
    )
    assert profile.status_code == 200
    assert profile.json()["health_id"].startswith("HB-")
    assert profile.json()["full_name"] == patient.full_name

    updated = await client.patch(
        "/api/v1/health-profile/me",
        headers=patient_headers,
        json={
            "phone": "+1-555-0101",
            "blood_group": "O+",
            "emergency_contact_name": "Alex Patient",
            "emergency_contact_phone": "+1-555-0102",
            "allergies": "Penicillin",
            "conditions": "Asthma",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["phone"] == "+1-555-0101"
    assert updated.json()["blood_group"] == "O+"
    assert updated.json()["allergies"] == "Penicillin"

    other_profile = await client.get(
        "/api/v1/health-profile/me", headers=other_headers
    )
    assert other_profile.status_code == 200
    assert other_profile.json()["health_id"] != profile.json()["health_id"]
    assert other_profile.json()["allergies"] is None

    forbidden = await client.get(
        "/api/v1/health-profile/me", headers=doctor_headers
    )
    unauthorized = await client.get("/api/v1/health-profile/me")
    assert forbidden.status_code == 403
    assert unauthorized.status_code == 401


@pytest.mark.asyncio
async def test_health_profile_rejects_invalid_blood_group(client, db_session):
    patient = User(
        email="invalid-health-profile@example.test",
        hashed_password="unused",
        full_name="Invalid Health Profile",
        role=UserRole.PATIENT,
    )
    db_session.add(patient)
    await db_session.commit()
    await db_session.refresh(patient)
    headers = {"Authorization": f"Bearer {create_access_token(patient.id)}"}

    response = await client.patch(
        "/api/v1/health-profile/me",
        headers=headers,
        json={"blood_group": "unknown"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patient_registration_creates_digital_health_identity(client, db_session):
    registration = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "new-health-profile@example.test",
            "password": "Password123!",
            "full_name": "New Profile Patient",
            "role": "PATIENT",
        },
    )

    assert registration.status_code == 201
    profile = await db_session.scalar(
        select(HealthProfile).where(
            HealthProfile.user_id == registration.json()["id"]
        )
    )
    assert profile is not None
    assert profile.health_id.startswith("HB-")
