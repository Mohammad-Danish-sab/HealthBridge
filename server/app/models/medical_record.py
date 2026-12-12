import enum
from datetime import datetime, date
from sqlalchemy import Column, String, Integer, Float, ForeignKey, Date, DateTime, Text, Enum, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from app.models.user import Base
from app.core.time import utc_now

class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), unique=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=False)
    diagnosis = Column(Text, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    appointment = relationship("Appointment", backref="prescription")
    patient = relationship("User", foreign_keys=[patient_id], backref="patient_prescriptions")
    doctor = relationship("DoctorProfile", foreign_keys=[doctor_id], backref="doctor_prescriptions")
    items = relationship("PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan")

class PrescriptionItem(Base):
    __tablename__ = "prescription_items"

    id = Column(Integer, primary_key=True, index=True)
    prescription_id = Column(Integer, ForeignKey("prescriptions.id", ondelete="CASCADE"), nullable=False)
    medicine_name = Column(String, nullable=False)
    dosage = Column(String, nullable=False)         
    frequency = Column(String, nullable=False)      
    duration = Column(String, nullable=False)       
    instructions = Column(String, nullable=True)    

    prescription = relationship("Prescription", back_populates="items")

class LabReport(Base):
    __tablename__ = "lab_reports"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctor_profiles.id", ondelete="CASCADE"), nullable=True)
    test_name = Column(String, nullable=False)
    report_url = Column(String, nullable=False)      
    summary = Column(Text, nullable=True)
    test_date = Column(Date, nullable=False, default=date.today)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    patient = relationship("User", foreign_keys=[patient_id], backref="patient_lab_reports")
    doctor = relationship("DoctorProfile", foreign_keys=[doctor_id], backref="doctor_lab_reports")


class HealthDocument(Base):
    __tablename__ = "health_documents"
    __table_args__ = (
        UniqueConstraint(
            "patient_id",
            "content_fingerprint",
            name="uq_health_documents_patient_fingerprint",
        ),
    )

    id = Column(String(36), primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    storage_key = Column(String(36), unique=True, nullable=False)
    content_fingerprint = Column(String(64), nullable=True)
    content_type = Column(String(100), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    category = Column(String(50), nullable=False, default="Other")
    folder = Column(String(500), nullable=False, default="")
    description = Column(Text, nullable=True)
    tags = Column(JSON, nullable=False, default=list)
    doctor = Column(String(200), nullable=True)
    facility = Column(String(200), nullable=True)
    document_date = Column(Date, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    patient = relationship("User", foreign_keys=[patient_id], backref="health_documents")


class MedicalDocumentShare(Base):
    __tablename__ = "medical_document_shares"

    id = Column(String(36), primary_key=True, index=True)
    document_id = Column(
        String(36),
        ForeignKey("health_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient = Column(String(200), nullable=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    access_count = Column(Integer, nullable=False, default=0)
    last_accessed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("HealthDocument", foreign_keys=[document_id])
    patient = relationship("User", foreign_keys=[patient_id])


class HealthDocumentEvent(Base):
    __tablename__ = "health_document_events"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id = Column(String(36), nullable=True, index=True)
    document_name = Column(String(255), nullable=False)
    event_type = Column(String(30), nullable=False)
    summary = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    patient = relationship("User", foreign_keys=[patient_id])


class MedicalLockerPin(Base):
    __tablename__ = "medical_locker_pins"

    patient_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    pin_hash = Column(String(255), nullable=False)
    failed_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class MedicalLockerSession(Base):
    __tablename__ = "medical_locker_sessions"

    id = Column(String(36), primary_key=True, index=True)
    patient_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expires_at = Column(DateTime(timezone=True), nullable=False)
    last_activity_at = Column(DateTime(timezone=True), nullable=False)
