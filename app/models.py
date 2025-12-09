
# app/models.py

from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Text,
    ForeignKey,
)
from sqlalchemy.orm import relationship

from .database import Base


def now_bd():
    """
    Return current local time (your Windows time zone).
    Since your PC is set to Bangladesh time, this is effectively BD time.
    """
    return datetime.now()


# -------------------- PATIENT --------------------


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    unique_patient_id = Column(String(255), unique=True, index=True, nullable=True)  # unique patient identifier
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=True)  # made nullable for compatibility
    password_hash = Column(String(255), nullable=True)  # alternative password field

    age = Column(Integer, nullable=True)
    gender = Column(String(50), nullable=True)
    date_of_birth = Column(DateTime, nullable=True)  # date of birth
    condition = Column(String(500), nullable=True)  # primary medical condition
    height = Column(String(50), nullable=True)  # patient height

    created_at = Column(DateTime, default=now_bd)

    # relationships
    records = relationship("PatientRecord", back_populates="patient")
    conversations = relationship("ConversationHistory", back_populates="patient")
    feedbacks = relationship("Feedback", back_populates="patient")
    appointments = relationship("Appointment", back_populates="patient")


# -------------------- DOCTOR --------------------


class Doctor(Base):
    __tablename__ = "doctors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)

    specialization = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=now_bd)

    # relationships
    feedbacks = relationship("Feedback", back_populates="doctor")
    appointments = relationship("Appointment", back_populates="doctor")
    availability = relationship("DoctorAvailability", back_populates="doctor", cascade="all, delete-orphan")


# -------------------- PATIENT RECORD (REPORT / PRESCRIPTION) --------------------


class PatientRecord(Base):
    __tablename__ = "patient_records"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    # snapshot of patient name at the time of upload
    patient_name = Column(String(255), nullable=True)

    title = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    file_path = Column(String(500), nullable=True)  # path to uploaded report / prescription
    
    # Medical record fields
    details = Column(Text, nullable=True)  # patient visit details
    diagnosis = Column(Text, nullable=True)  # diagnosis
    prescription = Column(Text, nullable=True)  # prescription details (legacy)
    visit_date = Column(DateTime, nullable=True)  # date of visit
    
    # Additional medical fields for doctors.py
    chief_complaint = Column(Text, nullable=True)  # chief complaint
    treatment = Column(Text, nullable=True)  # treatment plan
    vital_signs = Column(Text, nullable=True)  # vital signs
    prescriptions = Column(Text, nullable=True)  # prescriptions (new field)
    lab_results = Column(Text, nullable=True)  # lab results
    notes = Column(Text, nullable=True)  # additional notes
    ai_summary = Column(Text, nullable=True)  # AI generated summary of the record

    created_at = Column(DateTime, default=now_bd)

    # relationships
    patient = relationship("Patient", back_populates="records")


# -------------------- CONVERSATION HISTORY --------------------


class ConversationHistory(Base):
    __tablename__ = "conversation_history"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    # snapshot of patient name for easy display in DB Browser
    patient_name = Column(String(255), nullable=True)

    session_id = Column(String(255), nullable=True)  # optional session identifier
    message = Column(Text, nullable=False)  # user's message
    response = Column(Text, nullable=False)  # AI's response
    message_type = Column(String(50), nullable=True)  # "text" or "voice"
    timestamp = Column(DateTime, default=now_bd)  # when the conversation happened

    created_at = Column(DateTime, default=now_bd)

    patient = relationship("Patient", back_populates="conversations")
    feedbacks = relationship("Feedback", back_populates="conversation")


# -------------------- FEEDBACK (DOCTOR NOTES / RATING) --------------------


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)

    conversation_id = Column(Integer, ForeignKey("conversation_history.id"), nullable=True)

    rating = Column(Integer, nullable=True)  # optional rating (1–5 etc.)
    comments = Column(Text, nullable=True)   # doctor’s written feedback

    created_at = Column(DateTime, default=now_bd)

    # relationships
    patient = relationship("Patient", back_populates="feedbacks")
    doctor = relationship("Doctor", back_populates="feedbacks")
    conversation = relationship("ConversationHistory", back_populates="feedbacks")


# -------------------- DOCTOR FEEDBACK ON RECORDS --------------------


class DoctorFeedback(Base):
    __tablename__ = "doctor_feedback"

    id = Column(Integer, primary_key=True, index=True)

    record_id = Column(Integer, ForeignKey("patient_records.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    
    # snapshot names for easy display
    patient_name = Column(String(255), nullable=True)
    doctor_name = Column(String(255), nullable=True)
    
    feedback = Column(Text, nullable=True)  # doctor's feedback text (legacy)
    feedback_text = Column(Text, nullable=True)  # doctor's feedback text (new field)
    recommendations = Column(Text, nullable=True)  # doctor's recommendations
    timestamp = Column(DateTime, default=now_bd)  # when feedback was given
    created_at = Column(DateTime, default=now_bd)  # when feedback was created

    # relationships
    record = relationship("PatientRecord")
    doctor = relationship("Doctor")


# -------------------- DOCTOR AVAILABILITY --------------------


class DoctorAvailability(Base):
    __tablename__ = "doctor_availability"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    day_of_week = Column(Integer, nullable=False)  # 0 = Monday ... 6 = Sunday
    start_time = Column(String(10), nullable=False)  # "09:00"
    end_time = Column(String(10), nullable=False)    # "17:00"
    created_at = Column(DateTime, default=now_bd)

    doctor = relationship("Doctor", back_populates="availability")


# -------------------- SPECIALIZATION VISITING HOURS --------------------


class SpecializationAvailability(Base):
    __tablename__ = "specialization_availability"

    id = Column(Integer, primary_key=True, index=True)
    specialization = Column(String(255), nullable=False)
    day_of_week = Column(Integer, nullable=False)  # 0 = Monday ... 6 = Sunday
    start_time = Column(String(10), nullable=False)  # "09:00"
    end_time = Column(String(10), nullable=False)    # "17:00"
    created_at = Column(DateTime, default=now_bd)



# -------------------- APPOINTMENTS --------------------


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)
    
    appointment_time = Column(DateTime, nullable=False)
    status = Column(String(50), default="scheduled")  # scheduled, completed, cancelled
    reason = Column(String(255), nullable=True)
    
    created_at = Column(DateTime, default=now_bd)

    # relationships
    patient = relationship("Patient", back_populates="appointments")
    doctor = relationship("Doctor", back_populates="appointments")


# -------------------- DOCTOR TIME SLOTS --------------------


class DoctorTimeSlot(Base):
    __tablename__ = "doctor_time_slots"

    id = Column(Integer, primary_key=True, index=True)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False, index=True)
    slot_time = Column(DateTime, nullable=False, index=True)
    status = Column(String(50), default="available")  # available, booked, cancelled
    created_at = Column(DateTime, default=now_bd)

    doctor = relationship("Doctor")


# -------------------- INTERVAL-BASED AI SUMMARIES --------------------


class PatientIntervalSummary(Base):
    __tablename__ = "patient_interval_summaries"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("doctors.id"), nullable=False)

    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    
    summary_text = Column(Text, nullable=False)
    
    created_at = Column(DateTime, default=now_bd)

    # relationships
    patient = relationship("Patient")
    doctor = relationship("Doctor")
