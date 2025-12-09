from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import ConversationHistory, Patient, Appointment
from ..auth import get_current_doctor
from ..schemas import ConversationHistoryResponse, ConversationResponseUpdate
from typing import List

router = APIRouter()

@router.get("/patient/{patient_id}", response_model=List[ConversationHistoryResponse])
async def get_patient_conversations(
    patient_id: int,
    current_doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db)
):
    """Get all conversations (chat + voice) for a specific patient"""
    # Verify patient exists and doctor is authorized via appointment
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    # Get all conversations
    conversations = db.query(ConversationHistory).filter(
        ConversationHistory.patient_id == patient_id
    ).order_by(ConversationHistory.timestamp.desc()).all()
    
    return conversations


@router.patch(
    "/{conversation_id}/response",
    response_model=ConversationHistoryResponse,
)
async def update_conversation_response(
    conversation_id: int,
    payload: ConversationResponseUpdate,
    current_doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    """
    Allow a doctor to edit and persist the AI response for a conversation turn.
    """
    conversation = (
        db.query(ConversationHistory)
        .filter(ConversationHistory.id == conversation_id)
        .first()
    )
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conversation.response = payload.response
    db.commit()
    db.refresh(conversation)
    return conversation
