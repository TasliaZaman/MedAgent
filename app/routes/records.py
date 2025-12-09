
# app/routes/records.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
import os

from ..database import get_db
from .. import models, schemas

router = APIRouter(
    prefix="/records",
    tags=["records"],
)

DEFAULT_LLM_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")


# ---------- CREATE PATIENT RECORD ----------

@router.post("/", response_model=schemas.PatientRecordOut)
def create_patient_record(
    record_in: schemas.PatientRecordCreate,
    db: Session = Depends(get_db),
):
    patient = db.query(models.Patient).filter(models.Patient.id == record_in.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Persist any uploaded file path (documents or images)
    file_path = record_in.file_path

    # Generate AI Summary if not provided
    ai_summary_text = record_in.ai_summary
    if not ai_summary_text:
        try:
            from openai import OpenAI
            
            api_key = os.getenv("OPENAI_API_KEY")
            if api_key:
                client = OpenAI(api_key=api_key)
                
                # Construct prompt content from available fields
                content_parts = []
                if record_in.details: content_parts.append(f"Details: {record_in.details}")
                if record_in.diagnosis: content_parts.append(f"Diagnosis: {record_in.diagnosis}")
                if record_in.prescription: content_parts.append(f"Prescription: {record_in.prescription}")
                if record_in.title: content_parts.append(f"Title: {record_in.title}")
                if record_in.description: content_parts.append(f"Description: {record_in.description}")
                
                if content_parts:
                    full_content = "\n".join(content_parts)
                    prompt = f"Summarize the following medical record details into a concise clinical summary:\n\n{full_content}"
                    
                    response = client.chat.completions.create(
                        model=DEFAULT_LLM_MODEL,
                        messages=[
                            {"role": "system", "content": "You are a helpful medical assistant. Summarize the medical record concisely."},
                            {"role": "user", "content": prompt}
                        ],
                        max_tokens=200
                    )
                    ai_summary_text = response.choices[0].message.content
        except Exception as e:
            print(f"Failed to generate AI summary: {e}")
            # Continue without summary if generation fails

    now = datetime.now()

    record = models.PatientRecord(
        patient_id=patient.id,
        patient_name=patient.name,
        title=record_in.title,
        description=record_in.description,
        file_path=file_path,
        details=record_in.details,
        diagnosis=record_in.diagnosis,
        prescription=record_in.prescription,
        ai_summary=ai_summary_text,
        visit_date=now,
        created_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


# ---------- LIST RECORDS FOR ONE PATIENT ----------

@router.get("/patient/{patient_id}", response_model=list[schemas.PatientRecordOut])
def get_patient_records(patient_id: int, db: Session = Depends(get_db)):
    records = (
        db.query(models.PatientRecord)
        .filter(models.PatientRecord.patient_id == patient_id)
        .order_by(models.PatientRecord.created_at.desc())
        .all()
    )
    return records


# ---------- ADD DOCTOR FEEDBACK ----------

@router.post("/feedback", response_model=schemas.FeedbackOut)
def add_feedback(
    feedback_in: schemas.FeedbackRequest,
    db: Session = Depends(get_db),
):
    record = db.query(models.PatientRecord).filter(models.PatientRecord.id == feedback_in.record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")

    doctor = db.query(models.Doctor).filter(models.Doctor.id == feedback_in.doctor_id).first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")

    fb = models.DoctorFeedback(
        record_id=record.id,
        doctor_id=doctor.id,
        patient_name=record.patient_name,
        doctor_name=doctor.name,
        feedback=feedback_in.feedback,
        timestamp=datetime.now(),
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


# ---------- LIST FEEDBACK FOR ONE RECORD ----------

@router.get("/{record_id}/feedbacks", response_model=list[schemas.FeedbackOut])
def get_feedbacks_for_record(record_id: int, db: Session = Depends(get_db)):
    feedbacks = (
        db.query(models.DoctorFeedback)
        .filter(models.DoctorFeedback.record_id == record_id)
        .order_by(models.DoctorFeedback.timestamp.desc())
        .all()
    )
    return feedbacks
