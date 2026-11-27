import pytest

from app.api.deps import hash_password, verify_password
from app.models.user import User, UserRole
from app.reset_admin_password import reset_admin_password


@pytest.mark.asyncio
async def test_admin_password_reset_updates_only_the_admin_password(db_session):
    admin = User(
        email="reset-admin@test.com",
        username="admin",
        hashed_password=hash_password("OldAdminPassword123!"),
        full_name="Reset Admin",
        role=UserRole.ADMIN,
    )
    patient = User(
        email="reset-patient@test.com",
        hashed_password=hash_password("PatientPassword123!"),
        full_name="Patient User",
        role=UserRole.PATIENT,
    )
    db_session.add_all([admin, patient])
    await db_session.commit()
    old_patient_hash = patient.hashed_password

    updated = await reset_admin_password(
        db_session,
        email=" RESET-ADMIN@TEST.COM ",
        password="a-different-unique-admin-passphrase",
    )

    assert updated.id == admin.id
    assert verify_password("a-different-unique-admin-passphrase", updated.hashed_password)
    assert not verify_password("OldAdminPassword123!", updated.hashed_password)
    assert patient.hashed_password == old_patient_hash


@pytest.mark.asyncio
async def test_admin_password_reset_rejects_non_admin_accounts(db_session):
    db_session.add(
        User(
            email="reset-patient@test.com",
            hashed_password=hash_password("PatientPassword123!"),
            full_name="Patient User",
            role=UserRole.PATIENT,
        )
    )
    await db_session.commit()

    with pytest.raises(ValueError, match="No administrator account"):
        await reset_admin_password(
            db_session,
            email="reset-patient@test.com",
            password="a-different-unique-admin-passphrase",
        )


@pytest.mark.asyncio
async def test_admin_password_reset_rejects_weak_passwords(db_session):
    db_session.add(
        User(
            email="reset-admin@test.com",
            username="admin",
            hashed_password=hash_password("OldAdminPassword123!"),
            full_name="Reset Admin",
            role=UserRole.ADMIN,
        )
    )
    await db_session.commit()

    with pytest.raises(ValueError, match="at least 16 characters"):
        await reset_admin_password(
            db_session,
            email="reset-admin@test.com",
            password="short",
        )
