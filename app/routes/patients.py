
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Patient
from ..schemas import PatientRegistration, PatientLogin, PatientResponse, Token
from ..auth import create_access_token, get_current_patient, hash_password, verify_password
from datetime import datetime, date
import uuid

router = APIRouter()


def _parse_date_of_birth(value):
    """
    Accept a few common date string formats from the frontend and return a datetime.
    Returns None if empty; raises HTTPException 400 on invalid format.
    """
    if value is None or value == "":
        return None

    # Already a datetime/date
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())

    # Try common formats: HTML date input (YYYY-MM-DD) first
    formats = ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d")
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue

    # Last-resort: ISO parser
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid date_of_birth format. Use YYYY-MM-DD or MM/DD/YYYY.",
        )


@router.post("/register", response_model=dict)
async def register_patient(patient_data: PatientRegistration, db: Session = Depends(get_db)):
    # Basic validation before hitting the DB
    if patient_data.password != patient_data.password_confirm:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    # Enforce unique email
    existing = db.query(Patient).filter(Patient.email == patient_data.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="A patient with this email already exists")

    unique_id = str(uuid.uuid4())

    # Hash the password
    hashed_password = hash_password(patient_data.password)
    dob = _parse_date_of_birth(patient_data.date_of_birth)

    new_patient = Patient(
        unique_patient_id=unique_id,
        name=patient_data.name,
        email=patient_data.email,
        # Populate both fields for compatibility with old/new password columns
        password_hash=hashed_password,
        hashed_password=hashed_password,
        date_of_birth=dob,
        condition=patient_data.condition,
        height=patient_data.height
    )

    db.add(new_patient)
    db.commit()
    db.refresh(new_patient)

    access_token = create_access_token(data={"sub": str(new_patient.id), "type": "patient"})

    return {
        "message": "Patient registered successfully",
        "unique_patient_id": unique_id,
        "access_token": access_token,
        "token_type": "bearer"
    }

@router.post("/login", response_model=Token)
async def login_patient(login_data: PatientLogin, db: Session = Depends(get_db)):
    patient = db.query(Patient).filter(Patient.email == login_data.email).first()

    if not patient:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Support both password_hash and hashed_password columns
    stored_hash = patient.password_hash or patient.hashed_password
    if not stored_hash:
        raise HTTPException(status_code=401, detail="Password not set for this account")

    # Verify the password
    if not verify_password(login_data.password, stored_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    access_token = create_access_token(data={"sub": str(patient.id), "type": "patient"})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "role": "patient"
    }

@router.get("/profile", response_model=PatientResponse)
async def get_patient_profile(current_patient: Patient = Depends(get_current_patient)):
    return current_patient
