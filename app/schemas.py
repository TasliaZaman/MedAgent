
# app/schemas.py

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr


# Helper base config for ORM mode (Pydantic v2)
class ORMConfig(BaseModel):
    class Config:
        from_attributes = True


# -------------------- AUTH / TOKEN --------------------


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str  # "patient" or "doctor"


# -------------------- PATIENT --------------------


class PatientBase(BaseModel):
    name: str
    email: EmailStr
    age: Optional[int] = None
    gender: Optional[str] = None


class PatientRegistration(PatientBase):
    password: str
    password_confirm: str  # Password confirmation from frontend
    date_of_birth: str  # Accept as string from frontend
    condition: Optional[str] = None
    height: Optional[str] = None


class PatientLogin(BaseModel):
    email: EmailStr
    password: str


class PatientResponse(PatientBase, ORMConfig):
    id: int
    created_at: datetime


# -------------------- DOCTOR --------------------


class DoctorBase(BaseModel):
    name: str
    email: EmailStr
    specialization: Optional[str] = None


class DoctorRegistration(DoctorBase):
    password: str


class DoctorLogin(BaseModel):
    email: EmailStr
    password: str


class DoctorResponse(DoctorBase, ORMConfig):
    id: int
    created_at: datetime


class DoctorAvailabilityCreate(BaseModel):
    day_of_week: int  # 0 = Monday ... 6 = Sunday
    start_time: str   # "09:00"
    end_time: str     # "17:00"


class DoctorAvailabilityResponse(ORMConfig):
    id: int
    doctor_id: int
    day_of_week: int
    start_time: str
    end_time: str
    created_at: datetime


class DoctorAvailabilityUpdateResponse(BaseModel):
    slots: List[DoctorAvailabilityResponse]
    notification: str


# -------------------- SPECIALIZATION VISITING HOURS --------------------


class SpecializationAvailabilityCreate(BaseModel):
    specialization: str
    day_of_week: int
    start_time: str
    end_time: str


class SpecializationAvailabilitySlot(ORMConfig):
    id: int
    specialization: str
    day_of_week: int
    start_time: str
    end_time: str
    created_at: datetime


class SpecializationAvailabilityGroup(BaseModel):
    specialization: str
    slots: List[SpecializationAvailabilitySlot] = []


# -------------------- PATIENT RECORD (REPORT / PRESCRIPTION) --------------------


class PatientRecordCreate(BaseModel):
    patient_id: int
    title: Optional[str] = None
    description: Optional[str] = None
    file_path: Optional[str] = None  # backend will set this after upload
    details: Optional[str] = None
    diagnosis: Optional[str] = None
    prescription: Optional[str] = None
    ai_summary: Optional[str] = None


class PatientRecordResponse(ORMConfig):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    file_path: Optional[str] = None
    ai_summary: Optional[str] = None
    created_at: datetime


class PatientRecordOut(ORMConfig):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    file_path: Optional[str] = None
    details: Optional[str] = None
    diagnosis: Optional[str] = None
    prescription: Optional[str] = None
    ai_summary: Optional[str] = None
    visit_date: Optional[datetime] = None
    created_at: datetime


# -------------------- DOCTOR FEEDBACK ON RECORDS --------------------


class FeedbackRequest(BaseModel):
    record_id: int
    doctor_id: int
    feedback: str


class FeedbackOut(ORMConfig):
    id: int
    record_id: int
    doctor_id: int
    patient_name: Optional[str] = None
    doctor_name: Optional[str] = None
    feedback: str
    timestamp: datetime


class DoctorFeedbackCreate(BaseModel):
    record_id: int
    feedback_text: str
    recommendations: Optional[str] = None


class DoctorFeedbackResponse(ORMConfig):
    id: int
    record_id: int
    doctor_id: int
    patient_name: Optional[str] = None
    doctor_name: Optional[str] = None
    feedback_text: Optional[str] = None
    recommendations: Optional[str] = None
    timestamp: datetime



# -------------------- CHAT / CONVERSATION --------------------


class ChatRequest(BaseModel):
    patient_id: int
    message: str


class ChatResponse(BaseModel):
    reply: str
    conversation_id: Optional[int] = None


class ConversationCreate(BaseModel):
    patient_id: Optional[int] = None
    message: str
    session_id: Optional[str] = None
    image_path: Optional[str] = None  # optional path to uploaded image
    message_type: Optional[str] = "text"  # "text", "voice", or "image"


class ConversationOut(ORMConfig):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    session_id: Optional[str] = None
    message: str
    response: str
    message_type: Optional[str] = None
    timestamp: datetime
    created_at: datetime


class ConversationHistoryItem(ORMConfig):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    role: str
    message: str
    created_at: datetime


class ConversationListResponse(BaseModel):
    items: List[ConversationHistoryItem]


# For doctor-facing conversation history
class ConversationHistoryResponse(ORMConfig):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    session_id: Optional[str] = None
    message: str
    response: str
    message_type: Optional[str] = None
    timestamp: Optional[datetime] = None
    created_at: datetime


class ConversationResponseUpdate(BaseModel):
    """
    Allows a doctor to override the AI response text for a conversation turn.
    """
    response: str



# -------------------- FEEDBACK (DOCTOR NOTES / RATING) --------------------


class FeedbackCreate(BaseModel):
    patient_id: int
    doctor_id: int
    conversation_id: Optional[int] = None
    rating: Optional[int] = None
    comments: Optional[str] = None


class FeedbackResponse(ORMConfig):
    id: int
    patient_id: int
    doctor_id: int
    conversation_id: Optional[int] = None
    rating: Optional[int] = None
    comments: Optional[str] = None
    created_at: datetime


# -------------------- DOCTOR DASHBOARD SUMMARIES --------------------


class PatientSummary(BaseModel):
    """
    Used by doctors.py to show one row per patient in the dashboard
    """
    id: int
    unique_patient_id: Optional[str] = None
    name: str
    age: Optional[int] = None
    date_of_birth: Optional[datetime] = None
    condition: Optional[str] = None
    created_at: datetime
    total_records: int
    last_visit: Optional[datetime] = None


class PatientDetailResponse(ORMConfig):
    """
    Detailed patient view for doctors, includes patient info and all records
    """
    id: int
    unique_patient_id: Optional[str] = None
    name: str
    email: str
    age: Optional[int] = None
    gender: Optional[str] = None
    date_of_birth: Optional[datetime] = None
    condition: Optional[str] = None
    created_at: datetime
    records: List["PatientRecordOut"] = []


# -------------------- APPOINTMENTS --------------------


class AppointmentCreate(BaseModel):
    doctor_id: int
    appointment_time: datetime
    reason: Optional[str] = None


class AppointmentResponse(ORMConfig):
    id: int
    patient_id: int
    doctor_id: int
    doctor_name: Optional[str] = None
    specialization: Optional[str] = None
    appointment_time: datetime
    status: str
    reason: Optional[str] = None
    created_at: datetime


class DoctorListResponse(ORMConfig):
    id: int
    name: str
    specialization: Optional[str] = None
    email: str


# -------------------- DOCTOR TIME SLOTS --------------------


class DoctorTimeSlotCreate(BaseModel):
    slot_time: datetime


class DoctorTimeSlotResponse(ORMConfig):
    id: int
    doctor_id: int
    slot_time: datetime
    status: str
    created_at: datetime


class ConversationSummaryRequest(BaseModel):
    """
    Doctor asks: 'Give me summary of this patient's history between X and Y'
    """
    patient_id: int
    from_datetime: datetime
    to_datetime: datetime


class ConversationSummaryResponse(BaseModel):
    patient_id: int
    patient_name: str
    from_datetime: datetime
    to_datetime: datetime
    summary: str


# -------------------- MISC --------------------


class SimpleMessage(BaseModel):
    message: str


# -------------------- INTERVAL SUMMARY --------------------


class IntervalSummaryCreate(BaseModel):
    start_bd: Optional[str] = None  # ISO format, e.g. "2025-11-01T00:00"
    end_bd: Optional[str] = None    # ISO format
    model: Optional[str] = None     # Optional doctor-only override for LLM model


class IntervalSummaryResponse(ORMConfig):
    id: int
    patient_id: int
    doctor_id: int
    start_date: datetime
    end_date: datetime
    summary_text: str
    created_at: datetime
