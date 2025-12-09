"""
Seed default specialization visiting hours so patients can browse schedules before booking.
Run: python seed_visiting_hours.py
"""

from app.database import SessionLocal, engine
from app import models

# Default visiting hours: list of (specialization, [(day_of_week, start, end), ...])
DEFAULT_VISITING_HOURS = {
    "Cardiology": [(0, "09:00", "13:00"), (1, "09:00", "13:00"), (2, "09:00", "13:00"), (3, "09:00", "13:00"), (4, "09:00", "13:00")],
    "Neurology": [(0, "10:00", "14:00"), (1, "10:00", "14:00"), (2, "10:00", "14:00"), (3, "10:00", "14:00")],
    "Pediatrics": [(1, "15:00", "19:00"), (2, "15:00", "19:00"), (3, "15:00", "19:00"), (4, "15:00", "19:00"), (5, "15:00", "19:00")],
    "Dermatology": [(2, "11:00", "15:00"), (3, "11:00", "15:00"), (4, "11:00", "15:00"), (5, "11:00", "15:00"), (6, "11:00", "15:00")],
}


def seed():
    # Ensure table exists
    models.Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for specialization, slots in DEFAULT_VISITING_HOURS.items():
            for day, start, end in slots:
                exists = (
                    db.query(models.SpecializationAvailability)
                    .filter(
                        models.SpecializationAvailability.specialization == specialization,
                        models.SpecializationAvailability.day_of_week == day,
                        models.SpecializationAvailability.start_time == start,
                        models.SpecializationAvailability.end_time == end,
                    )
                    .first()
                )
                if exists:
                    continue
                db.add(
                    models.SpecializationAvailability(
                        specialization=specialization,
                        day_of_week=day,
                        start_time=start,
                        end_time=end,
                    )
                )
        db.commit()
        print("Seeded specialization visiting hours.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
