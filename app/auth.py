import hashlib
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Patient, Doctor

"""
Simplified auth module for local / academic use.

- No jose / JWT dependency
- No passlib
- Tokens are simple strings: "patient:<id>" or "doctor:<id>"
- Passwords hashed with SHA-256 (not for production, but fine for this project)
"""

# Frontend sends "Authorization: Bearer <token>"
# We define tokenUrl to match patient login endpoint, but we decode type inside token.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/patients/login")


# ========== PASSWORD HASHING ==========

def hash_password(password: str) -> str:
    """
    Very simple SHA-256 hash.
    Good enough for demo / coursework. Not for real production.
    """
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return hash_password(plain_password) == hashed_password


# ========== TOKEN CREATION ==========

def create_access_token(data: dict) -> str:
    """
    Instead of JWT, we just encode user type + id into a simple string.

    data should contain:
      - "type": "patient" or "doctor"
      - "sub": user id as string

    Returns tokens like:
      - "patient:3"
      - "doctor:1"
    """
    user_type = data.get("type")
    user_id = data.get("sub")

    if not user_type or not user_id:
        raise ValueError("create_access_token requires 'type' and 'sub' in data")

    return f"{user_type}:{user_id}"


# ========== INTERNAL HELPERS ==========

def _parse_token(token: str) -> tuple[str, int]:
    """
    Parse "patient:3" or "doctor:1" into (type, id).

    Raises HTTP 401 if invalid.
    """
    try:
        user_type, user_id_str = token.split(":", 1)
        user_id = int(user_id_str)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token format",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user_type not in ("patient", "doctor"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user type in token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user_type, user_id


# ========== DEPENDENCIES FOR ROUTES ==========

def get_current_patient(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Patient:
    """
    Extract current patient from Bearer token.

    Accepts only tokens like "patient:<id>".
    """
    user_type, user_id = _parse_token(token)

    if user_type != "patient":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated as patient",
            headers={"WWW-Authenticate": "Bearer"},
        )

    patient: Optional[Patient] = (
        db.query(Patient).filter(Patient.id == user_id).first()
    )
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Patient not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return patient


def get_current_doctor(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Doctor:
    """
    Extract current doctor from Bearer token.

    Accepts only tokens like "doctor:<id>".
    """
    user_type, user_id = _parse_token(token)

    if user_type != "doctor":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated as doctor",
            headers={"WWW-Authenticate": "Bearer"},
        )

    doctor: Optional[Doctor] = (
        db.query(Doctor).filter(Doctor.id == user_id).first()
    )
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Doctor not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return doctor
