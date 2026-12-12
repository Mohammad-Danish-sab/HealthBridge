from datetime import timedelta

import pytest

from app.api.deps import create_access_token
from app.core.time import utc_now
from app.models.medical_record import MedicalDocumentShare
from app.models.user import User, UserRole


@pytest.mark.asyncio
async def test_locker_pin_setup_verification_and_session(client, db_session):
    patient = User(
        email="locker-pin@example.test",
        hashed_password="unused",
        full_name="PIN Patient",
        role=UserRole.PATIENT,
    )
    db_session.add(patient)
    await db_session.commit()
    await db_session.refresh(patient)
    headers = {"Authorization": f"Bearer {create_access_token(patient.id)}"}

    status = await client.get("/api/v1/medical-locker/pin/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["configured"] is False

    setup = await client.post(
        "/api/v1/medical-locker/pin/setup",
        headers=headers,
        json={"pin": "2468", "confirm_pin": "2468"},
    )
    assert setup.status_code == 200

    wrong = await client.post(
        "/api/v1/medical-locker/pin/verify",
        headers=headers,
        json={"pin": "0000"},
    )
    assert wrong.status_code == 401

    verified = await client.post(
        "/api/v1/medical-locker/pin/verify",
        headers=headers,
        json={"pin": "2468"},
    )
    assert verified.status_code == 200
    locker_token = verified.json()["locker_token"]

    locked_headers = {**headers, "X-Locker-Token": locker_token}
    documents = await client.get(
        "/api/v1/medical-locker/documents",
        headers=locked_headers,
    )
    assert documents.status_code == 200

    locked = await client.post(
        "/api/v1/medical-locker/lock",
        headers=headers,
    )
    assert locked.status_code == 200


@pytest.mark.asyncio
async def test_patient_can_manage_private_encrypted_locker_document(
    client, db_session, tmp_path, monkeypatch
):
    from app.api.v1 import medical_locker

    monkeypatch.setattr(medical_locker, "STORAGE_DIR", tmp_path)
    patient = User(
        email="locker-patient@example.test",
        hashed_password="unused",
        full_name="Locker Patient",
        role=UserRole.PATIENT,
    )
    other_patient = User(
        email="other-locker-patient@example.test",
        hashed_password="unused",
        full_name="Other Patient",
        role=UserRole.PATIENT,
    )
    db_session.add_all([patient, other_patient])
    await db_session.commit()
    await db_session.refresh(patient)
    await db_session.refresh(other_patient)
    patient_headers = {
        "Authorization": f"Bearer {create_access_token(patient.id)}"
    }
    other_headers = {
        "Authorization": f"Bearer {create_access_token(other_patient.id)}"
    }
    original = b"%PDF-1.7\nprivate medical report"

    upload = await client.post(
        "/api/v1/medical-locker/documents",
        headers=patient_headers,
        files={"file": ("blood-test.pdf", original, "application/pdf")},
        data={
            "category": "Lab report",
            "folder": "2026/Labs",
            "description": "Annual blood work",
            "tags": "annual, blood",
            "doctor": "Dr. Example",
            "facility": "Example Lab",
        },
    )
    assert upload.status_code == 201
    document = upload.json()
    assert document["name"] == "blood-test.pdf"
    assert document["category"] == "Lab report"
    assert document["tags"] == ["annual", "blood"]

    encrypted_path = next(tmp_path.iterdir())
    stored_content = encrypted_path.read_bytes()
    assert stored_content != original

    own_list = await client.get(
        "/api/v1/medical-locker/documents?search=Example",
        headers=patient_headers,
    )
    assert [item["id"] for item in own_list.json()] == [document["id"]]

    denied_list = await client.get(
        "/api/v1/medical-locker/documents",
        headers=other_headers,
    )
    assert denied_list.status_code == 200
    assert denied_list.json() == []
    denied_file = await client.get(
        f"/api/v1/medical-locker/documents/{document['id']}/content",
        headers=other_headers,
    )
    assert denied_file.status_code == 404

    preview = await client.get(
        f"/api/v1/medical-locker/documents/{document['id']}/content",
        headers=patient_headers,
    )
    assert preview.status_code == 200
    assert preview.content == original
    assert preview.headers["content-disposition"].startswith("inline;")
    assert preview.headers["cache-control"] == "private, no-store"

    download = await client.get(
        f"/api/v1/medical-locker/documents/{document['id']}/content?download=true",
        headers=patient_headers,
    )
    assert download.headers["content-disposition"].startswith("attachment;")

    updated = await client.patch(
        f"/api/v1/medical-locker/documents/{document['id']}",
        headers=patient_headers,
        json={"name": "Annual blood results", "tags": ["annual"]},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Annual blood results"

    assert (
        await client.delete(
            f"/api/v1/medical-locker/documents/{document['id']}",
            headers=other_headers,
        )
    ).status_code == 404
    deleted = await client.delete(
        f"/api/v1/medical-locker/documents/{document['id']}",
        headers=patient_headers,
    )
    assert deleted.status_code == 204
    assert not encrypted_path.exists()
    activity = await client.get(
        "/api/v1/medical-locker/activity",
        headers=patient_headers,
    )
    assert activity.status_code == 200
    event_types = [event["event_type"] for event in activity.json()]
    assert {"uploaded", "previewed", "downloaded", "updated", "deleted"} <= set(
        event_types
    )


@pytest.mark.asyncio
async def test_locker_rejects_invalid_and_duplicate_uploads(
    client, db_session, tmp_path, monkeypatch
):
    from app.api.v1 import medical_locker

    monkeypatch.setattr(medical_locker, "STORAGE_DIR", tmp_path)
    patient = User(
        email="locker-validation@example.test",
        hashed_password="unused",
        full_name="Validation Patient",
        role=UserRole.PATIENT,
    )
    db_session.add(patient)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {create_access_token(patient.id)}"}

    disguised_pdf = await client.post(
        "/api/v1/medical-locker/documents",
        headers=headers,
        files={"file": ("report.pdf", b"not a PDF", "application/pdf")},
    )
    unsupported = await client.post(
        "/api/v1/medical-locker/documents",
        headers=headers,
        files={"file": ("report.docx", b"not supported", "application/octet-stream")},
    )
    first_upload = await client.post(
        "/api/v1/medical-locker/documents",
        headers=headers,
        files={
            "file": (
                "annual-blood-test.pdf",
                b"%PDF-1.7\nprivate report",
                "application/pdf",
            )
        },
    )
    duplicate = await client.post(
        "/api/v1/medical-locker/documents",
        headers=headers,
        files={
            "file": (
                "a-copy-with-another-name.pdf",
                b"%PDF-1.7\nprivate report",
                "application/pdf",
            )
        },
    )
    other_patient = User(
        email="locker-duplicate-other@example.test",
        hashed_password="unused",
        full_name="Other Patient",
        role=UserRole.PATIENT,
    )
    db_session.add(other_patient)
    await db_session.commit()
    await db_session.refresh(other_patient)
    other_upload = await client.post(
        "/api/v1/medical-locker/documents",
        headers={
            "Authorization": f"Bearer {create_access_token(other_patient.id)}"
        },
        files={
            "file": (
                "annual-blood-test.pdf",
                b"%PDF-1.7\nprivate report",
                "application/pdf",
            )
        },
    )
    unauthorized = await client.get("/api/v1/medical-locker/documents")

    assert disguised_pdf.status_code == 415
    assert unsupported.status_code == 415
    assert first_upload.status_code == 201
    assert first_upload.json()["category"] == "Lab report"
    assert duplicate.status_code == 409
    assert other_upload.status_code == 201
    assert unauthorized.status_code == 401
    assert len(list(tmp_path.iterdir())) == 2


@pytest.mark.asyncio
async def test_patient_can_issue_expiring_revocable_read_only_share(
    client, db_session, tmp_path, monkeypatch
):
    from app.api.v1 import medical_locker

    monkeypatch.setattr(medical_locker, "STORAGE_DIR", tmp_path)
    owner = User(
        email="share-owner@example.test",
        hashed_password="unused",
        full_name="Share Owner",
        role=UserRole.PATIENT,
    )
    other_patient = User(
        email="share-other@example.test",
        hashed_password="unused",
        full_name="Other Patient",
        role=UserRole.PATIENT,
    )
    db_session.add_all([owner, other_patient])
    await db_session.commit()
    await db_session.refresh(owner)
    await db_session.refresh(other_patient)
    owner_headers = {"Authorization": f"Bearer {create_access_token(owner.id)}"}
    other_headers = {
        "Authorization": f"Bearer {create_access_token(other_patient.id)}"
    }

    uploaded = await client.post(
        "/api/v1/medical-locker/documents",
        headers=owner_headers,
        files={"file": ("share-report.pdf", b"%PDF-1.7\nshared", "application/pdf")},
    )
    document_id = uploaded.json()["id"]
    created = await client.post(
        f"/api/v1/medical-locker/documents/{document_id}/shares",
        headers=owner_headers,
        json={"recipient": "Dr. Example", "expires_in_hours": 1},
    )
    assert created.status_code == 201
    share = created.json()
    token = share["token"]
    stored_share = await db_session.get(MedicalDocumentShare, share["id"])
    assert stored_share.token_hash != token
    assert len(stored_share.token_hash) == 64

    denied_create = await client.post(
        f"/api/v1/medical-locker/documents/{document_id}/shares",
        headers=other_headers,
        json={},
    )
    assert denied_create.status_code == 404

    access = await client.post(
        "/api/v1/medical-locker/shared/access",
        json={"token": token},
    )
    assert access.status_code == 200
    assert access.content == b"%PDF-1.7\nshared"
    assert access.headers["cache-control"] == "private, no-store"
    assert access.headers["referrer-policy"] == "no-referrer"

    activity = await client.get(
        f"/api/v1/medical-locker/documents/{document_id}/shares",
        headers=owner_headers,
    )
    assert activity.status_code == 200
    assert activity.json()[0]["access_count"] == 1
    assert "token" not in activity.json()[0]

    revoked = await client.delete(
        f"/api/v1/medical-locker/documents/{document_id}/shares/{share['id']}",
        headers=owner_headers,
    )
    assert revoked.status_code == 204
    history = await client.get(
        "/api/v1/medical-locker/activity",
        headers=owner_headers,
    )
    assert {"shared", "share_accessed", "share_revoked"} <= {
        event["event_type"] for event in history.json()
    }
    after_revoke = await client.post(
        "/api/v1/medical-locker/shared/access",
        json={"token": token},
    )
    assert after_revoke.status_code == 404

    expiring = await client.post(
        f"/api/v1/medical-locker/documents/{document_id}/shares",
        headers=owner_headers,
        json={"expires_in_hours": 1},
    )
    expiring_share = await db_session.get(
        MedicalDocumentShare, expiring.json()["id"]
    )
    expiring_share.expires_at = utc_now() - timedelta(seconds=1)
    await db_session.commit()
    expired_access = await client.post(
        "/api/v1/medical-locker/shared/access",
        json={"token": expiring.json()["token"]},
    )
    assert expired_access.status_code == 404
