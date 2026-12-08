from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def normalize_phone(value: str) -> str:
    digits = "".join(character for character in value if character.isdigit())
    if len(digits) < 8 or len(digits) > 15:
        raise ValueError("Enter a valid WhatsApp number with country code.")
    return "+" + digits


class WhatsAppVerificationStart(BaseModel):
    phone: str = Field(max_length=30)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return normalize_phone(value)


class WhatsAppVerificationCheck(BaseModel):
    otp: str = Field(min_length=4, max_length=10)

    @field_validator("otp")
    @classmethod
    def validate_otp(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("OTP must contain digits only.")
        return value


class WhatsAppPreferenceUpdate(BaseModel):
    appointment_notifications: Optional[bool] = None
    payment_notifications: Optional[bool] = None
    prescription_notifications: Optional[bool] = None
    medicine_reminders: Optional[bool] = None
    follow_up_reminders: Optional[bool] = None
    lab_report_notifications: Optional[bool] = None
    general_notifications: Optional[bool] = None
    promotional_notifications: Optional[bool] = None


class WhatsAppStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    phone: Optional[str] = None
    verified: bool
    verified_at: Optional[datetime] = None


class WhatsAppPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    appointment_notifications: bool
    payment_notifications: bool
    prescription_notifications: bool
    medicine_reminders: bool
    follow_up_reminders: bool
    lab_report_notifications: bool
    general_notifications: bool
    promotional_notifications: bool


class WhatsAppTemplateSend(BaseModel):
    phone: Optional[str] = None
    user_id: Optional[int] = None
    template_name: str = Field(min_length=1, max_length=255)
    language_code: str = Field(default="en", max_length=35)
    parameters: list[str] = Field(default_factory=list, max_length=20)
