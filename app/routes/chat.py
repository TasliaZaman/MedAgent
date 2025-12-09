
# app/routes/chat.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime

from ..database import get_db
from .. import models, schemas
from ..auth import get_current_patient
from ..services.chatgpt import get_medical_response  # your existing function

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
)


@router.post("/", response_model=schemas.ConversationOut)
async def chat_with_patient(
    payload: schemas.ConversationCreate,
    db: Session = Depends(get_db),
    current_patient: models.Patient = Depends(get_current_patient),
):
    """
    Handles a single chat turn for a patient.
    Accepts optional image_path for vision analysis.
    """
    # Call your AI service (synchronous helper)
    ai_answer = get_medical_response(
        message=payload.message,
        patient=current_patient,
        db=db,
        image_path=payload.image_path,
    )

    message_type = payload.message_type or ("image" if payload.image_path else "text")
    # Generate a simple session ID if none provided. Helps grouping conversation turns.
    session_id = payload.session_id or f"session-{current_patient.id}"

    conv = models.ConversationHistory(
        patient_id=current_patient.id,
        patient_name=current_patient.name,
        session_id=session_id,
        message=payload.message,
        response=ai_answer,
        message_type=message_type,
        timestamp=datetime.now(),  # local BD time from your PC
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/history", response_model=list[schemas.ConversationOut])
def get_history_for_current_patient(
    db: Session = Depends(get_db),
    current_patient: models.Patient = Depends(get_current_patient),
):
    """
    Return conversation history for the logged-in patient.
    """
    conversations = (
        db.query(models.ConversationHistory)
        .filter(models.ConversationHistory.patient_id == current_patient.id)
        .order_by(models.ConversationHistory.timestamp.desc())
        .all()
    )
    return conversations


@router.get("/history/{patient_id}", response_model=list[schemas.ConversationOut])
def get_history_for_patient_id(patient_id: int, db: Session = Depends(get_db)):
    """
    Existing endpoint kept for doctor tooling; no auth restriction here.
    """
    conversations = (
        db.query(models.ConversationHistory)
        .filter(models.ConversationHistory.patient_id == patient_id)
        .order_by(models.ConversationHistory.timestamp.desc())
        .all()
    )
    return conversations
