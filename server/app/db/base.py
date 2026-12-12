from app.models.user import Base
from app.models.user import User
from app.models.health_profile import HealthProfile
from app.models.doctor import DoctorProfile, DoctorAvailability
from app.models.appointment import Appointment
from app.models.medical_record import (
    Prescription,
    PrescriptionItem,
    LabReport,
    HealthDocument,
    MedicalDocumentShare,
    HealthDocumentEvent,
    MedicalLockerPin,
    MedicalLockerSession,
)
from app.models.pharmacy import (
    Medicine,
    MedicineBatch,
    OrderItemBatch,
    Pharmacy,
    Order,
    OrderItem,
    Complaint,
    AuditLog,
)
from app.models.communication import Conversation, ChatMessage, Notification
from app.models.whatsapp import (
    WhatsAppVerification,
    WhatsAppPreference,
    WhatsAppMessage,
)