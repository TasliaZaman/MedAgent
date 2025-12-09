"""
Database Migration Script for Doctor Panel System
This script adds the new tables for doctors, patient records, and doctor feedback
while preserving existing patient and conversation data.
"""

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

# Import models
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from app.database import Base, DATABASE_URL
from app.models import Doctor, PatientRecord, DoctorFeedback, Patient, ConversationHistory

load_dotenv()

def migrate_database():
    """Run database migration to add new tables"""
    print("Starting database migration...")
    
    # Create engine
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {})
    
    # Get inspector to check existing tables
    inspector = inspect(engine)
    existing_tables = inspector.get_table_names()
    
    print(f"Existing tables: {existing_tables}")
    
    # Create all tables (this will only create new ones, existing ones are preserved)
    print("Creating new tables...")
    Base.metadata.create_all(bind=engine)
    
    # Verify new tables were created
    inspector = inspect(engine)
    new_tables = inspector.get_table_names()
    
    print(f"\nAll tables after migration: {new_tables}")
    
    # Check which tables were added
    added_tables = set(new_tables) - set(existing_tables)
    if added_tables:
        print(f"\n✓ Successfully added tables: {added_tables}")
    else:
        print("\n✓ All tables already exist")
    
    print("\n✓ Migration completed successfully!")
    print("\nNew tables:")
    print("  - doctors: Store doctor information and credentials")
    print("  - patient_records: Store patient visit records")
    print("  - doctor_feedbacks: Store doctor feedback on patient records")
    
    return True

if __name__ == "__main__":
    try:
        migrate_database()
    except Exception as e:
        print(f"\n✗ Migration failed: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
