"""
Seed sample doctor time slots so patients can see bookable times.
Run: python seed_time_slots.py
"""

from datetime import datetime, timedelta

from app.database import SessionLocal, engine
from app import models


def seed(doctor_id: int = 1):
    models.Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        base_date = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        slots_to_add = []
        # Create two slots per day for the next 5 days
        for offset in range(0, 5):
            day_start = base_date + timedelta(days=offset)
            slots_to_add.append(day_start)
            slots_to_add.append(day_start.replace(hour=11))

        created = 0
        for slot_time in slots_to_add:
            exists = (
                db.query(models.DoctorTimeSlot)
                .filter(
                    models.DoctorTimeSlot.doctor_id == doctor_id,
                    models.DoctorTimeSlot.slot_time == slot_time,
                )
                .first()
            )
            if exists:
                continue
            db.add(
                models.DoctorTimeSlot(
                    doctor_id=doctor_id,
                    slot_time=slot_time,
                    status="available",
                )
            )
            created += 1
        db.commit()
        print(f"Seeded {created} slots for doctor {doctor_id}.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
