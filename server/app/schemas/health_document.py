from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class HealthDocumentUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    category: Optional[str] = Field(default=None, min_length=1, max_length=50)
    folder: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=5000)
    tags: Optional[list[str]] = Field(default=None, max_length=30)
    doctor: Optional[str] = Field(default=None, max_length=200)
    facility: Optional[str] = Field(default=None, max_length=200)
    document_date: Optional[date] = None


class HealthDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    original_filename: str
    content_type: str
    size_bytes: int
    category: str
    folder: str
    description: Optional[str] = None
    tags: list[str]
    doctor: Optional[str] = None
    facility: Optional[str] = None
    document_date: Optional[date] = None
    created_at: datetime
    updated_at: datetime


class MedicalDocumentShareCreate(BaseModel):
    recipient: Optional[str] = Field(default=None, max_length=200)
    expires_in_hours: int = Field(default=24, ge=1, le=720)


class MedicalDocumentShareResponse(BaseModel):
    id: str
    recipient: Optional[str] = None
    status: Literal["active", "expired", "revoked"]
    expires_at: datetime
    revoked_at: Optional[datetime] = None
    access_count: int
    last_accessed_at: Optional[datetime] = None
    created_at: datetime


class MedicalDocumentShareCreated(MedicalDocumentShareResponse):
    token: str


class MedicalDocumentShareAccess(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class HealthDocumentEventResponse(BaseModel):
    id: int
    document_id: Optional[str] = None
    document_name: str
    event_type: str
    summary: str
    created_at: datetime


class MedicalLockerPinInput(BaseModel):
    pin: str = Field(pattern=r"^\d{4}$")


class MedicalLockerPinSetup(BaseModel):
    pin: str = Field(pattern=r"^\d{4}$")
    confirm_pin: str = Field(pattern=r"^\d{4}$")


class MedicalLockerPinChange(BaseModel):
    current_pin: str = Field(pattern=r"^\d{4}$")
    new_pin: str = Field(pattern=r"^\d{4}$")
    confirm_pin: str = Field(pattern=r"^\d{4}$")


class MedicalLockerPinReset(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    new_pin: str = Field(pattern=r"^\d{4}$")
    confirm_pin: str = Field(pattern=r"^\d{4}$")
    otp: str | None = Field(default=None, pattern=r"^\d{6}$")
