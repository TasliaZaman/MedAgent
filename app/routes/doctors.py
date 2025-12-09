from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import List, Optional, Tuple
from datetime import datetime, timedelta
import os

from ..database import get_db
from ..models import Doctor, Patient, PatientRecord, DoctorFeedback, ConversationHistory, PatientIntervalSummary, Appointment, DoctorAvailability, SpecializationAvailability
from ..schemas import (
    DoctorRegistration,
    DoctorLogin,
    DoctorResponse,
    DoctorAvailabilityCreate,
    DoctorAvailabilityResponse,
    DoctorAvailabilityUpdateResponse,
    PatientSummary,
    PatientDetailResponse,
    DoctorFeedbackCreate,
    DoctorFeedbackResponse,
    IntervalSummaryCreate,
    IntervalSummaryResponse,
)
from ..auth import create_access_token, get_current_doctor, hash_password, verify_password

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DEFAULT_LLM_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
ALLOWED_LLM_MODELS = {
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4.1",
    "gpt-4.1-mini",
}
ALLOWED_LLM_MODELS.add(DEFAULT_LLM_MODEL)

if not OPENAI_API_KEY:
    client: Optional[OpenAI] = None
else:
    client = OpenAI(api_key=OPENAI_API_KEY)

# Bangladesh is UTC+6 with no daylight savings.
BD_UTC_OFFSET = timedelta(hours=6)

router = APIRouter()


# ========== AUTH & PROFILE ==========

@router.post("/register", response_model=dict)
async def register_doctor(doctor_data: DoctorRegistration, db: Session = Depends(get_db)):
    """Register a new doctor account and return a JWT token."""
    existing = db.query(Doctor).filter(Doctor.email == doctor_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="A doctor with this email already exists")

    password_hash = hash_password(doctor_data.password)
    doctor = Doctor(
        name=doctor_data.name,
        email=doctor_data.email,
        hashed_password=password_hash,
        specialization=doctor_data.specialization,
    )
    db.add(doctor)
    db.commit()
    db.refresh(doctor)

    access_token = create_access_token(data={"sub": str(doctor.id), "type": "doctor"})
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/login", response_model=dict)
async def login_doctor(login_data: DoctorLogin, db: Session = Depends(get_db)):
    """Doctor login with email + password."""
    doctor = db.query(Doctor).filter(Doctor.email == login_data.email).first()
    if not doctor or not verify_password(login_data.password, doctor.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token(data={"sub": str(doctor.id), "type": "doctor"})
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/profile", response_model=DoctorResponse)
async def get_doctor_profile(current_doctor: Doctor = Depends(get_current_doctor)):
    """Return current doctor profile."""
    return current_doctor


def _validate_availability_slot(slot: DoctorAvailabilityCreate):
    if slot.day_of_week < 0 or slot.day_of_week > 6:
        raise HTTPException(status_code=400, detail="day_of_week must be between 0 (Mon) and 6 (Sun)")
    start = _parse_hhmm(slot.start_time)
    end = _parse_hhmm(slot.end_time)
    if start >= end:
        raise HTTPException(status_code=400, detail="start_time must be before end_time")
    return start, end


@router.post("/availability", response_model=List[DoctorAvailabilityResponse])
async def set_doctor_availability(
    slots: List[DoctorAvailabilityCreate],
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """Replace the doctor's weekly availability with the provided slots."""
    db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == current_doctor.id).delete()
    saved: List[DoctorAvailability] = []
    for slot in slots:
        _validate_availability_slot(slot)
        saved.append(
            DoctorAvailability(
                doctor_id=current_doctor.id,
                day_of_week=slot.day_of_week,
                start_time=slot.start_time,
                end_time=slot.end_time,
            )
        )
    if saved:
        db.add_all(saved)
    db.commit()
    for s in saved:
        db.refresh(s)
    _sync_specialization_availability(current_doctor.specialization, saved, db)
    return saved


@router.get("/availability", response_model=List[DoctorAvailabilityResponse])
async def get_doctor_availability(
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """Return current doctor's weekly availability."""
    return (
        db.query(DoctorAvailability)
        .filter(DoctorAvailability.doctor_id == current_doctor.id)
        .order_by(DoctorAvailability.day_of_week.asc(), DoctorAvailability.start_time.asc())
        .all()
    )


def _availability_changed(before: list[DoctorAvailability], after: list[DoctorAvailability]) -> bool:
    def _normalize(slots: list[DoctorAvailability]) -> set[tuple[int, str, str]]:
        return {(s.day_of_week, s.start_time, s.end_time) for s in slots}
    return _normalize(before) != _normalize(after)


def _sync_specialization_availability(
    specialization: Optional[str],
    slots: list[DoctorAvailability],
    db: Session,
):
    """
    Mirror doctor availability into specialization-level visiting hours
    so patients can see times by specialty. This overwrites rows for the
    given specialization (acceptable for current use-case).
    """
    if not specialization:
        return
    db.query(SpecializationAvailability).filter(
        SpecializationAvailability.specialization == specialization
    ).delete()
    replacements: list[SpecializationAvailability] = []
    for slot in slots:
        replacements.append(
            SpecializationAvailability(
                specialization=specialization,
                day_of_week=slot.day_of_week,
                start_time=slot.start_time,
                end_time=slot.end_time,
            )
        )
    if replacements:
        db.add_all(replacements)
    db.commit()


@router.post("/availability/notify", response_model=DoctorAvailabilityUpdateResponse)
async def set_doctor_availability_with_notification(
    slots: List[DoctorAvailabilityCreate],
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """
    Update availability and return a notification message if anything changed.
    Also syncs specialization visiting hours for patient-facing view.
    """
    existing = (
        db.query(DoctorAvailability)
        .filter(DoctorAvailability.doctor_id == current_doctor.id)
        .all()
    )

    # Replace availability
    db.query(DoctorAvailability).filter(DoctorAvailability.doctor_id == current_doctor.id).delete()
    saved: List[DoctorAvailability] = []
    for slot in slots:
        _validate_availability_slot(slot)
        saved.append(
            DoctorAvailability(
                doctor_id=current_doctor.id,
                day_of_week=slot.day_of_week,
                start_time=slot.start_time,
                end_time=slot.end_time,
            )
        )
    if saved:
        db.add_all(saved)
    db.commit()
    for s in saved:
        db.refresh(s)

    changed = _availability_changed(existing, saved)
    notification_msg = (
        "Availability updated and patients can see the new times."
        if changed
        else "No availability changes detected."
    )

    _sync_specialization_availability(current_doctor.specialization, saved, db)

    return DoctorAvailabilityUpdateResponse(slots=saved, notification=notification_msg)


# ========== PATIENT LIST & DETAILS ==========

@router.get("/patients", response_model=List[PatientSummary])
async def list_patients(
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """
    List all patients with basic info + record stats for doctor dashboard.
    """
    # Show all patients (remove appointment restriction so doctors can browse everyone)
    patients = db.query(Patient).order_by(Patient.created_at.desc()).all()

    summaries: List[PatientSummary] = []
    for p in patients:
        # Aggregate record info
        total_records = db.query(func.count(PatientRecord.id)).filter(
            PatientRecord.patient_id == p.id
        ).scalar()

        last_visit = (
            db.query(func.max(PatientRecord.visit_date))
            .filter(PatientRecord.patient_id == p.id)
            .scalar()
        )

        summaries.append(
            PatientSummary(
                id=p.id,
                unique_patient_id=p.unique_patient_id,
                name=p.name,
                age=p.age,
                date_of_birth=p.date_of_birth,
                condition=p.condition,
                created_at=p.created_at,
                total_records=total_records or 0,
                last_visit=last_visit,
            )
        )

    return summaries


@router.get("/patients/{patient_id}", response_model=PatientDetailResponse)
async def get_patient_details(
    patient_id: int,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """
    Detailed patient view for doctors.
    Includes all medical records with nested feedbacks.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Eager-load records ordered by visit_date desc
    records = (
        db.query(PatientRecord)
        .filter(PatientRecord.patient_id == patient_id)
        .order_by(PatientRecord.visit_date.desc())
        .all()
    )
    patient.records = records

    return patient


# ========== DOCTOR FEEDBACK ON RECORDS ==========

@router.post("/feedback", response_model=DoctorFeedbackResponse)
async def create_feedback(
    feedback_data: DoctorFeedbackCreate,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """Allow doctor to attach feedback to a specific patient record."""
    record = db.query(PatientRecord).filter(PatientRecord.id == feedback_data.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Patient record not found")

    feedback = DoctorFeedback(
        record_id=record.id,
        doctor_id=current_doctor.id,
        feedback_text=feedback_data.feedback_text,
        recommendations=feedback_data.recommendations,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)

    return feedback


@router.get("/records/{record_id}/feedbacks", response_model=List[DoctorFeedbackResponse])
async def list_feedbacks_for_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """Optional helper endpoint – not strictly needed by current frontend."""
    record = db.query(PatientRecord).filter(PatientRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Patient record not found")

    feedbacks = (
        db.query(DoctorFeedback)
        .filter(DoctorFeedback.record_id == record_id)
        .order_by(DoctorFeedback.created_at.desc())
        .all()
    )
    return feedbacks


# ========== AI SUMMARIES FOR DOCTORS ==========

def _build_bd_time_range(
    start_bd: Optional[str],
    end_bd: Optional[str],
) -> Tuple[datetime, datetime, datetime, datetime]:
    """
    Convert input ISO strings (Bangladesh local time) into UTC datetimes
    for DB queries, and also return the normalized BD-local datetimes.

    We treat Bangladesh as UTC+6 with no DST and do manual offset math
    to avoid needing tzdata/ZoneInfo on Windows.
    """
    # "now" in BD = UTC now + 6h
    now_utc = datetime.utcnow()
    now_bd = now_utc + BD_UTC_OFFSET

    if start_bd:
        # Expect format like "2025-11-01T00:00"
        start_local = datetime.fromisoformat(start_bd)
    else:
        # Default: last 30 days in BD
        start_local = now_bd - timedelta(days=30)

    if end_bd:
        end_local = datetime.fromisoformat(end_bd)
    else:
        end_local = now_bd

    # At this point, start_local and end_local are naive datetimes
    # representing Bangladesh local time. Convert to UTC by subtracting 6h.
    start_utc = start_local - BD_UTC_OFFSET
    end_utc = end_local - BD_UTC_OFFSET

    return start_local, end_local, start_utc, end_utc


def _require_openai_client() -> OpenAI:
    if client is None:
        raise HTTPException(
            status_code=500,
            detail="OPENAI_API_KEY is not configured on the server for AI summarisation.",
        )
    return client


def _resolve_model(requested_model: Optional[str]) -> str:
    """
    Allow doctors to override the LLM model while keeping a safe allowlist.
    Patients never hit these endpoints, so the override stays doctor-only.
    """
    model_name = (requested_model or "").strip()
    if not model_name:
        return DEFAULT_LLM_MODEL
    if model_name not in ALLOWED_LLM_MODELS:
        allowed = ", ".join(sorted(ALLOWED_LLM_MODELS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported model '{model_name}'. Allowed models: {allowed}",
        )
    return model_name


def _parse_hhmm(value: str):
    try:
        return datetime.strptime(value, "%H:%M").time()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Time must be in HH:MM 24-hour format (e.g., 09:00)",
        )


def _build_history_text(
    patient: Patient,
    records: list[PatientRecord],
    conversations: list[ConversationHistory],
    start_local: datetime,
    end_local: datetime,
) -> str:
    """Turn structured DB data into a text block we can send to the LLM."""
    lines: list[str] = []

    lines.append(f"Patient name: {patient.name}")
    lines.append(f"Unique ID: {patient.unique_patient_id}")
    lines.append(f"Age: {patient.age}")
    lines.append(f"Primary condition (if any): {patient.condition or 'Not specified'}")
    lines.append("")
    lines.append(
        f"TIME WINDOW (Bangladesh, UTC+6): {start_local.isoformat()} → {end_local.isoformat()}"
    )
    lines.append("")

    lines.append("=== Clinical Visits / Medical Records in this period ===")
    if not records:
        lines.append("No medical records in this time range.")
    else:
        for i, rec in enumerate(records, start=1):
            lines.append(f"\nRecord {i}:")
            lines.append(f"- Visit date (UTC): {rec.visit_date.isoformat() if rec.visit_date else 'N/A'}")
            if rec.chief_complaint:
                lines.append(f"- Chief complaint: {rec.chief_complaint}")
            if rec.diagnosis:
                lines.append(f"- Diagnosis: {rec.diagnosis}")
            if rec.treatment:
                lines.append(f"- Treatment: {rec.treatment}")
            if rec.vital_signs:
                lines.append(f"- Vital signs: {rec.vital_signs}")
            if rec.prescriptions:
                lines.append(f"- Prescriptions: {rec.prescriptions}")
            if rec.lab_results:
                lines.append(f"- Lab results: {rec.lab_results}")
            if rec.notes:
                lines.append(f"- Additional notes: {rec.notes}")

    lines.append("\n=== Patient–AI Conversation Highlights in this period ===")
    if not conversations:
        lines.append("No stored conversations in this time range.")
    else:
        for i, conv in enumerate(conversations, start=1):
            lines.append(f"\nConversation turn {i}:")
            lines.append(f"- Timestamp (UTC): {conv.timestamp.isoformat() if conv.timestamp else 'N/A'}")
            lines.append(f"- Patient message: {conv.message}")
            lines.append(f"- AI response: {conv.response}")

    return "\n".join(lines)


def _generate_summary_payload(
    patient: Patient,
    records: list[PatientRecord],
    conversations: list[ConversationHistory],
    start_local: datetime,
    end_local: datetime,
    model: str,
) -> dict:
    """Internal helper that actually talks to the OpenAI API."""
    openai_client = _require_openai_client()

    history_text = _build_history_text(
        patient=patient,
        records=records,
        conversations=conversations,
        start_local=start_local,
        end_local=end_local,
    )

    system_prompt = (
        "You are an AI assistant helping a medical doctor in Bangladesh. "
        "You will receive structured information about a single patient: demographics, "
        "clinical visit records, and excerpts from previous AI–patient conversations, "
        "all restricted to a specific Bangladesh time window. "
        "Your job is to produce a concise but clinically useful summary focusing on:\n"
        "1) Presenting complaints & symptom patterns over time\n"
        "2) Key diagnoses and differential considerations\n"
        "3) Important investigations and results\n"
        "4) Treatments so far (medications, lifestyle, etc.)\n"
        "5) Red-flag issues or follow-up needs the doctor should be aware of\n\n"
        "Do NOT invent new medical facts. Only infer what reasonably follows from the data. "
        "Write in clear, short paragraphs using bullet points where helpful."
    )

    user_prompt = (
        "Summarise the following patient history for a doctor. "
        "Timestamps in the text may be UTC or described as Bangladesh local time (UTC+6). "
        "Keep all your reasoning implicit and only output the final summary.\n\n"
        f"{history_text}"
    )

    try:
        response = openai_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=800,
            temperature=0.4,
        )
        summary_text = response.choices[0].message.content

        # "Generated at" in BD local time = UTC now + 6h
        generated_at_bd = datetime.utcnow() + BD_UTC_OFFSET

        return {
            "summary": summary_text,
            "generated_at": generated_at_bd.isoformat(),
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate AI summary: {str(e)}",
        )


@router.get("/patients/{patient_id}/summary", response_model=str)
async def get_full_patient_summary(
    patient_id: int,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
    model: Optional[str] = None,
):
    """
    AI summary of the patient's *entire* history (all records + conversations).

    Returns just the summary text string for backwards-compatibility with the
    existing frontend that expects a plain string.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Use a very wide time window (effectively 'all time')
    start_local, end_local, start_utc, end_utc = _build_bd_time_range(
        start_bd=None,
        end_bd=None,
    )

    records = (
        db.query(PatientRecord)
        .filter(
            PatientRecord.patient_id == patient_id,
            PatientRecord.visit_date >= start_utc,
            PatientRecord.visit_date <= end_utc,
        )
        .order_by(PatientRecord.visit_date.asc())
        .all()
    )

    conversations = (
        db.query(ConversationHistory)
        .filter(
            ConversationHistory.patient_id == patient_id,
            ConversationHistory.timestamp >= start_utc,
            ConversationHistory.timestamp <= end_utc,
        )
        .order_by(ConversationHistory.timestamp.asc())
        .all()
    )

    model_name = _resolve_model(model)

    payload = _generate_summary_payload(
        patient=patient,
        records=records,
        conversations=conversations,
        start_local=start_local,
        end_local=end_local,
        model=model_name,
    )

    return payload["summary"]


@router.get("/patients/{patient_id}/summary-range", response_model=dict)
async def get_patient_summary_by_range(
    patient_id: int,
    start_bd: Optional[str] = None,
    end_bd: Optional[str] = None,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
    model: Optional[str] = None,
):
    """
    AI summary of patient history limited to a Bangladesh time range.

    Query params (ISO 8601 strings, Bangladesh local time, UTC+6):
      - start_bd: e.g. "2025-11-01T00:00"
      - end_bd:   e.g. "2025-11-30T23:59"
    If omitted, defaults to the last 30 days.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    start_local, end_local, start_utc, end_utc = _build_bd_time_range(start_bd, end_bd)

    # Query records and conversations within the UTC window
    records = (
        db.query(PatientRecord)
        .filter(
            PatientRecord.patient_id == patient_id,
            PatientRecord.visit_date >= start_utc,
            PatientRecord.visit_date <= end_utc,
        )
        .order_by(PatientRecord.visit_date.asc())
        .all()
    )

    conversations = (
        db.query(ConversationHistory)
        .filter(
            ConversationHistory.patient_id == patient_id,
            ConversationHistory.timestamp >= start_utc,
            ConversationHistory.timestamp <= end_utc,
        )
        .order_by(ConversationHistory.timestamp.asc())
        .all()
    )

    model_name = _resolve_model(model)

    summary_bits = _generate_summary_payload(
        patient=patient,
        records=records,
        conversations=conversations,
        start_local=start_local,
        end_local=end_local,
        model=model_name,
    )

    return {
        "patient_id": patient_id,
        "patient_name": patient.name,
        "total_visits": len(records),
        "start_bd": start_local.isoformat(),
        "end_bd": end_local.isoformat(),
        **summary_bits,
    }


# ========== INTERVAL SUMMARY STORAGE ==========


@router.post("/patients/{patient_id}/summary-interval", response_model=IntervalSummaryResponse)
async def create_interval_summary(
    patient_id: int,
    payload: IntervalSummaryCreate,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """
    Generate AND SAVE an AI summary for a specific time range.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    start_local, end_local, start_utc, end_utc = _build_bd_time_range(payload.start_bd, payload.end_bd)

    # Query records and conversations within the UTC window
    records = (
        db.query(PatientRecord)
        .filter(
            PatientRecord.patient_id == patient_id,
            PatientRecord.visit_date >= start_utc,
            PatientRecord.visit_date <= end_utc,
        )
        .order_by(PatientRecord.visit_date.asc())
        .all()
    )

    conversations = (
        db.query(ConversationHistory)
        .filter(
            ConversationHistory.patient_id == patient_id,
            ConversationHistory.timestamp >= start_utc,
            ConversationHistory.timestamp <= end_utc,
        )
        .order_by(ConversationHistory.timestamp.asc())
        .all()
    )

    # Generate summary text
    model_name = _resolve_model(payload.model)

    summary_bits = _generate_summary_payload(
        patient=patient,
        records=records,
        conversations=conversations,
        start_local=start_local,
        end_local=end_local,
        model=model_name,
    )
    
    summary_text = summary_bits["summary"]

    # Save to DB
    db_summary = PatientIntervalSummary(
        patient_id=patient.id,
        doctor_id=current_doctor.id,
        start_date=start_local, # Storing as local time for easier display, or UTC? 
                                # Let's stick to what the model expects. 
                                # If model is DateTime, it's naive. Let's store the BD time as that's what matters to the doctor.
        end_date=end_local,
        summary_text=summary_text,
        created_at=datetime.now() # BD time
    )
    db.add(db_summary)
    db.commit()
    db.refresh(db_summary)

    return db_summary


@router.get("/patients/{patient_id}/summary-interval", response_model=List[IntervalSummaryResponse])
async def list_interval_summaries(
    patient_id: int,
    db: Session = Depends(get_db),
    current_doctor: Doctor = Depends(get_current_doctor),
):
    """
    List all saved interval summaries for a patient.
    """
    summaries = (
        db.query(PatientIntervalSummary)
        .filter(PatientIntervalSummary.patient_id == patient_id)
        .order_by(PatientIntervalSummary.created_at.desc())
        .all()
    )
    return summaries
