import pytest

from app.api.deps import create_access_token
from app.models.user import User, UserRole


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


@pytest.mark.asyncio
async def test_locker_rejects_mismatched_and_unsupported_uploads(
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
    unauthorized = await client.get("/api/v1/medical-locker/documents")

    assert disguised_pdf.status_code == 415
    assert unsupported.status_code == 415
    assert unauthorized.status_code == 401
    assert list(tmp_path.iterdir()) == []
