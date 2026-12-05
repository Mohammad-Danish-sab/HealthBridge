from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


BloodGroup = Literal[
    "A+",
    "A-",
    "B+",
    "B-",
    "AB+",
    "AB-",
    "O+",
    "O-",
]


class HealthProfileUpdate(BaseModel):
    phone: Optional[str] = Field(default=None, max_length=30)
    date_of_birth: Optional[date] = None
    gender: Optional[str] = Field(default=None, max_length=40)
    blood_group: Optional[BloodGroup] = None
    emergency_contact_name: Optional[str] = Field(default=None, max_length=200)
    emergency_contact_phone: Optional[str] = Field(default=None, max_length=30)
    allergies: Optional[str] = Field(default=None, max_length=5000)
    conditions: Optional[str] = Field(default=None, max_length=5000)
    medications: Optional[str] = Field(default=None, max_length=5000)
    medical_history: Optional[str] = Field(default=None, max_length=10000)
    family_history: Optional[str] = Field(default=None, max_length=5000)


class HealthProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    health_id: str
    full_name: str
    email: str
    phone: Optional[str] = None
    date_of_birth: Optional[date] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    allergies: Optional[str] = None
    conditions: Optional[str] = None
    medications: Optional[str] = None
    medical_history: Optional[str] = None
    family_history: Optional[str] = None
    updated_at: datetime
