from typing import Optional, List
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.models.pharmacy import ComplaintStatus, OrderStatus
from app.schemas.user import UserResponse

class MedicineBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    manufacturer: str = Field(min_length=1, max_length=200)
    barcode: str | None = Field(default=None, max_length=128)
    composition: str | None = Field(default=None, max_length=2000)
    description: Optional[str] = None
    unit_price: float = Field(..., gt=0)
    requires_prescription: bool = False

    @field_validator("name", "manufacturer")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("barcode")
    @classmethod
    def normalize_barcode(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class MedicineBatchCreate(BaseModel):
    batch_number: str | None = Field(default=None, max_length=100)
    manufacturing_date: date
    expiry_date: date
    quantity: int = Field(..., gt=0)

    @field_validator("batch_number")
    @classmethod
    def normalize_batch_number(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_batch_dates(self) -> "MedicineBatchCreate":
        if self.manufacturing_date > date.today():
            raise ValueError("Manufacturing date cannot be in the future.")
        if self.expiry_date <= self.manufacturing_date:
            raise ValueError("Expiry date must be after the manufacturing date.")
        return self


class MedicineBatchUpdate(BaseModel):
    batch_number: str | None = Field(default=None, max_length=100)
    manufacturing_date: date | None = None
    expiry_date: date | None = None

    @field_validator("batch_number")
    @classmethod
    def normalize_batch_number(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def require_a_change(self) -> "MedicineBatchUpdate":
        if not self.model_fields_set:
            raise ValueError("Provide at least one batch field to update.")
        return self


class MedicineCreate(MedicineBase):
    composition: str = Field(min_length=1, max_length=2000)
    initial_batch: MedicineBatchCreate


class MedicineResponse(MedicineBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stock_quantity: int
    available_quantity: int
    is_active: bool
    created_at: datetime


class MedicineBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    medicine_id: int
    batch_number: str | None
    manufacturing_date: date | None
    expiry_date: date | None
    quantity: int
    created_at: datetime


class OrderItemCreate(BaseModel):
    medicine_id: int
    quantity: int = Field(..., gt=0)

class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    medicine_id: int
    quantity: int
    unit_price: float
    medicine: MedicineResponse


class OrderCreate(BaseModel):
    prescription_id: Optional[int] = None
    shipping_address: str = Field(max_length=500)
    items: List[OrderItemCreate]

    @field_validator("shipping_address")
    @classmethod
    def validate_shipping_address(cls, value: str) -> str:
        address = value.strip()
        if len(address) < 8:
            raise ValueError("Delivery address must be at least 8 characters.")
        return address


class OrderStatusUpdate(BaseModel):
    status: OrderStatus

class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    prescription_id: Optional[int] = None
    total_amount: float
    shipping_address: str
    status: OrderStatus
    created_at: datetime
    patient: UserResponse
    items: List[OrderItemResponse]


class PlatformStats(BaseModel):
    total_patients: int
    total_doctors: int
    verified_doctors: int
    total_appointments: int
    total_orders: int
    total_revenue: float


class ComplaintCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=4000)


class ComplaintResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    subject: str
    description: str
    status: ComplaintStatus
    resolution_notes: Optional[str] = None
    created_at: datetime
