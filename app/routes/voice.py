from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Patient, ConversationHistory
from ..schemas import VoiceTokenRequest, VoiceTokenResponse
from ..auth import get_current_patient
from ..services.livekit import create_token
import uuid

router = APIRouter()

@router.post("/voice/token", response_model=VoiceTokenResponse)
async def get_voice_token(
    token_request: VoiceTokenRequest,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db)
):
    try:
        participant_identity = f"patient_{current_patient.unique_patient_id}"

        token = create_token(
            room_name=token_request.room_name,
            participant_identity=participant_identity
        )

        return VoiceTokenResponse(
            token=token,
            room_name=token_request.room_name
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error creating voice token: {str(e)}")

@router.post("/voice/session")
async def create_voice_session(
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db)
):
    room_name = f"medical_session_{current_patient.unique_patient_id}_{uuid.uuid4().hex[:8]}"

    return {
        "room_name": room_name,
        "participant_identity": f"patient_{current_patient.unique_patient_id}",
        "message": "Voice session created successfully"
    }