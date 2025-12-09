from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import datetime

from .. import models, schemas
from ..database import get_db
from ..auth import get_current_patient, get_current_doctor

router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"],
)


def _parse_hhmm(value: str):
    return datetime.strptime(value, "%H:%M").time()


def _within_availability(doctor_id: int, when: datetime, db: Session) -> bool:
    """
    Returns True if no availability is set, or if the appointment falls within at least one slot.
    """
    slots = (
        db.query(models.DoctorAvailability)
        .filter(models.DoctorAvailability.doctor_id == doctor_id)
        .all()
    )
    if not slots:
        return True  # no slots defined -> allow all times

    weekday = when.weekday()
    for slot in slots:
        try:
            start = _parse_hhmm(slot.start_time)
            end = _parse_hhmm(slot.end_time)
        except Exception:
            continue
        if slot.day_of_week == weekday and start <= when.time() <= end:
            return True
    return False


def _ensure_shadow_entities(doctor: models.Doctor, patient: models.Patient, specialization: str):
    """
    Mirror doctor/patient into the specialization-specific DB to keep appointment data segregated.
    """
    SessionMaker = get_specialty_sessionmaker(specialization)
    spec_db = SessionMaker()
    try:
        if doctor and not spec_db.query(models.Doctor).filter(models.Doctor.id == doctor.id).first():
            spec_db.add(
                models.Doctor(
                    id=doctor.id,
                    name=doctor.name,
                    email=doctor.email,
                    hashed_password=doctor.hashed_password,
                    specialization=doctor.specialization,
                    created_at=doctor.created_at,
                )
            )
        if patient and not spec_db.query(models.Patient).filter(models.Patient.id == patient.id).first():
            spec_db.add(
                models.Patient(
                    id=patient.id,
                    unique_patient_id=patient.unique_patient_id,
                    name=patient.name,
                    email=patient.email,
                    hashed_password=patient.hashed_password,
                    password_hash=patient.password_hash,
                    age=patient.age,
                    gender=patient.gender,
                    date_of_birth=patient.date_of_birth,
                    condition=patient.condition,
                    height=patient.height,
                    created_at=patient.created_at,
                )
            )
        spec_db.commit()
    finally:
        spec_db.close()


def _mirror_appointment_to_specialty_db(
    appointment: models.Appointment,
    doctor: models.Doctor,
    patient: models.Patient,
    specialization: str,
):
    SessionMaker = get_specialty_sessionmaker(specialization)
    spec_db = SessionMaker()
    try:
        # Create tables if needed (engine already configured in sessionmaker)
        _ensure_shadow_entities(doctor, patient, specialization)
        existing = (
            spec_db.query(models.Appointment)
            .filter(models.Appointment.id == appointment.id)
            .first()
        )
        if not existing:
            shadow = models.Appointment(
                id=appointment.id,
                patient_id=appointment.patient_id,
                doctor_id=appointment.doctor_id,
                appointment_time=appointment.appointment_time,
                status=appointment.status,
                reason=appointment.reason,
                created_at=appointment.created_at,
            )
            spec_db.add(shadow)
            spec_db.commit()
    finally:
        spec_db.close()

@router.get("/doctors", response_model=List[schemas.DoctorListResponse])
def get_doctors(
    specialization: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    List all doctors, optionally filtered by specialization.
    """
    query = db.query(models.Doctor)
    if specialization:
        # Case-insensitive partial match could be better, but exact match for now
        query = query.filter(models.Doctor.specialization.ilike(f"%{specialization}%"))
    
    doctors = query.all()
    return doctors

@router.get("/specializations", response_model=List[str])
def get_specializations(db: Session = Depends(get_db)):
    """
    Get a list of all unique specializations available.
    """
    # This is a bit inefficient for large datasets but fine for now
    doctors = db.query(models.Doctor).all()
    specializations = set()
    for doc in doctors:
        if doc.specialization:
            # Split by comma if multiple specializations are stored in one string
            specs = [s.strip() for s in doc.specialization.split(',')]
            specializations.update(specs)
    
    return sorted(list(specializations))


@router.get("/visiting-hours", response_model=List[schemas.SpecializationAvailabilityGroup])
def list_visiting_hours(
    specialization: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Return visiting hours grouped by specialization so patients can see times before booking.
    """
    query = db.query(models.SpecializationAvailability)
    if specialization:
        query = query.filter(models.SpecializationAvailability.specialization.ilike(f"%{specialization}%"))

    slots = (
        query.order_by(
            models.SpecializationAvailability.specialization.asc(),
            models.SpecializationAvailability.day_of_week.asc(),
            models.SpecializationAvailability.start_time.asc(),
        ).all()
    )

    grouped: dict[str, list[schemas.SpecializationAvailabilitySlot]] = {}
    for slot in slots:
        spec_key = slot.specialization
        grouped.setdefault(spec_key, []).append(schemas.SpecializationAvailabilitySlot.from_orm(slot))

    response: list[schemas.SpecializationAvailabilityGroup] = []
    for spec, spec_slots in grouped.items():
        response.append(
            schemas.SpecializationAvailabilityGroup(
                specialization=spec,
                slots=spec_slots,
            )
        )

    # Sort groups alphabetically for stable output
    response.sort(key=lambda g: g.specialization.lower())
    return response


@router.get("/doctors/{doctor_id}/time-slots", response_model=List[schemas.DoctorTimeSlotResponse])
def list_time_slots_for_doctor(
    doctor_id: int,
    only_available: bool = True,
    db: Session = Depends(get_db),
):
    """
    List time slots for a doctor. By default returns only future, available slots.
    """
    now = datetime.now()
    query = (
        db.query(models.DoctorTimeSlot)
        .filter(models.DoctorTimeSlot.doctor_id == doctor_id)
        .filter(models.DoctorTimeSlot.slot_time >= now)
    )
    if only_available:
        query = query.filter(models.DoctorTimeSlot.status == "available")
    return query.order_by(models.DoctorTimeSlot.slot_time.asc()).all()


@router.post("/doctors/{doctor_id}/time-slots", response_model=List[schemas.DoctorTimeSlotResponse])
def create_time_slots_for_doctor(
    doctor_id: int,
    slots: List[schemas.DoctorTimeSlotCreate],
    db: Session = Depends(get_db),
    current_doctor: models.Doctor = Depends(get_current_doctor),
):
    """
    Allow a doctor to create future time slots patients can book.
    Skips duplicates; refuses to override booked slots.
    """
    if current_doctor.id != doctor_id:
        raise HTTPException(status_code=403, detail="You can only manage your own slots.")

    now = datetime.now()
    created: list[models.DoctorTimeSlot] = []

    for slot in slots:
        if slot.slot_time < now:
            continue
        existing = (
            db.query(models.DoctorTimeSlot)
            .filter(
                models.DoctorTimeSlot.doctor_id == doctor_id,
                models.DoctorTimeSlot.slot_time == slot.slot_time,
            )
            .first()
        )
        if existing:
            # If booked or already exists, do not overwrite
            continue
        new_slot = models.DoctorTimeSlot(
            doctor_id=doctor_id,
            slot_time=slot.slot_time,
            status="available",
        )
        db.add(new_slot)
        created.append(new_slot)

    db.commit()
    for item in created:
        db.refresh(item)

    # Return all future slots so the doctor sees the current schedule
    return (
        db.query(models.DoctorTimeSlot)
        .filter(models.DoctorTimeSlot.doctor_id == doctor_id, models.DoctorTimeSlot.slot_time >= now)
        .order_by(models.DoctorTimeSlot.slot_time.asc())
        .all()
    )

@router.post("/book", response_model=schemas.AppointmentResponse)
def book_appointment(
    appointment_data: schemas.AppointmentCreate,
    db: Session = Depends(get_db),
    current_patient: models.Patient = Depends(get_current_patient)
):
    """
    Book an appointment with a doctor.
    """
    # Check if doctor exists
    doctor = db.query(models.Doctor).filter(models.Doctor.id == appointment_data.doctor_id).first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found")
    if not doctor.specialization:
        raise HTTPException(status_code=400, detail="Doctor specialization is not set")

    # Check availability window if defined
    if not _within_availability(doctor.id, appointment_data.appointment_time, db):
        raise HTTPException(
            status_code=400,
            detail="Requested time is outside the doctor's availability",
        )

    # Ensure an open time slot exists (if doctor publishes slots)
    existing_slot = (
        db.query(models.DoctorTimeSlot)
        .filter(
            models.DoctorTimeSlot.doctor_id == doctor.id,
            models.DoctorTimeSlot.slot_time == appointment_data.appointment_time,
        )
        .first()
    )
    if existing_slot and existing_slot.status != "available":
        raise HTTPException(status_code=400, detail="This time slot is not available")

    # Prevent double booking at exact same time for the same doctor (simple check)
    clash = (
        db.query(models.Appointment)
        .filter(
            models.Appointment.doctor_id == doctor.id,
            models.Appointment.appointment_time == appointment_data.appointment_time,
            models.Appointment.status != "cancelled",
        )
        .first()
    )
    if clash:
        raise HTTPException(status_code=400, detail="This slot is already booked for the doctor")

    # Create appointment
    new_appointment = models.Appointment(
        patient_id=current_patient.id,
        doctor_id=appointment_data.doctor_id,
        appointment_time=appointment_data.appointment_time,
        reason=appointment_data.reason,
        status="scheduled"
    )
    
    db.add(new_appointment)
    db.commit()
    db.refresh(new_appointment)

    # If we had a time slot, mark it booked; otherwise, create a booked slot for tracking
    if existing_slot:
        existing_slot.status = "booked"
        db.commit()
    else:
        try:
            slot_record = models.DoctorTimeSlot(
                doctor_id=doctor.id,
                slot_time=appointment_data.appointment_time,
                status="booked",
            )
            db.add(slot_record)
            db.commit()
        except Exception:
            db.rollback()

    # Mirror into specialization-specific DB to keep records segmented
    try:
        _mirror_appointment_to_specialty_db(
            appointment=new_appointment,
            doctor=doctor,
            patient=current_patient,
            specialization=doctor.specialization,
        )
    except Exception as e:
        # Avoid failing the main booking if the mirror write fails
        print(f"Warning: failed to mirror appointment to specialty DB: {e}")
    
    # Construct response with doctor details
    return schemas.AppointmentResponse(
        id=new_appointment.id,
        patient_id=new_appointment.patient_id,
        doctor_id=new_appointment.doctor_id,
        doctor_name=doctor.name,
        specialization=doctor.specialization,
        appointment_time=new_appointment.appointment_time,
        status=new_appointment.status,
        reason=new_appointment.reason,
        created_at=new_appointment.created_at
    )

@router.get("/my-appointments", response_model=List[schemas.AppointmentResponse])
def get_my_appointments(
    db: Session = Depends(get_db),
    current_patient: models.Patient = Depends(get_current_patient)
):
    """
    Get all appointments for the current patient.
    """
    appointments = db.query(models.Appointment)\
        .filter(models.Appointment.patient_id == current_patient.id)\
        .order_by(models.Appointment.appointment_time.desc())\
        .all()
    
    response = []
    for appt in appointments:
        # Fetch doctor details (could be optimized with join)
        doctor = db.query(models.Doctor).filter(models.Doctor.id == appt.doctor_id).first()
        response.append(schemas.AppointmentResponse(
            id=appt.id,
            patient_id=appt.patient_id,
            doctor_id=appt.doctor_id,
            doctor_name=doctor.name if doctor else "Unknown",
            specialization=doctor.specialization if doctor else None,
            appointment_time=appt.appointment_time,
            status=appt.status,
            reason=appt.reason,
            created_at=appt.created_at
        ))
        
    return response
