from datetime import date, datetime
from typing import Optional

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
