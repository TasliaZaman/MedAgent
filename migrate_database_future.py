#!/usr/bin/env python3

"""
Database migration script for future use
This script will update the Patient model with new fields when needed
"""

import os
import sqlite3
from datetime import date, datetime
from app.auth import hash_password
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./medical_agent.db")
DB_PATH = DATABASE_URL.replace("sqlite:///", "")

def migrate_database():
    """Migrate existing database to new schema - FOR FUTURE USE ONLY."""
    print("Starting database migration...")
    print("WARNING: This will modify existing patient records")

    response = input("Are you sure you want to continue? (yes/no): ")
    if response.lower() != 'yes':
        print("Migration cancelled")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Check if new columns exist
        cursor.execute("PRAGMA table_info(patients)")
        columns = [column[1] for column in cursor.fetchall()]

        # Add password_hash column if it doesn't exist
        if 'password_hash' not in columns:
            print("Adding password_hash column...")
            cursor.execute("ALTER TABLE patients ADD COLUMN password_hash TEXT")

            # Set a default password for existing patients (they'll need to reset)
            default_password_hash = hash_password("changeme123")
            cursor.execute("UPDATE patients SET password_hash = ? WHERE password_hash IS NULL",
                         (default_password_hash,))
            print("Set default password 'changeme123' for existing patients")

        # Add date_of_birth column if it doesn't exist
        if 'date_of_birth' not in columns:
            print("Adding date_of_birth column...")
            cursor.execute("ALTER TABLE patients ADD COLUMN date_of_birth DATE")

            # Calculate approximate birth date from age for existing patients
            cursor.execute("SELECT id, age FROM patients WHERE date_of_birth IS NULL")
            patients = cursor.fetchall()

            current_year = datetime.now().year
            for patient_id, age in patients:
                if age:
                    birth_year = current_year - age
                    # Use January 1st as default birth date
                    birth_date = date(birth_year, 1, 1)
                    cursor.execute("UPDATE patients SET date_of_birth = ? WHERE id = ?",
                                 (birth_date, patient_id))

            print(f"Set approximate birth dates for {len(patients)} existing patients")

        conn.commit()
        print("Database migration completed successfully!")
        print("\nIMPORTANT: Existing patients have default password 'changeme123'")
        print("They should change their password after logging in.")

    except Exception as e:
        print(f"Migration failed: {e}")
        conn.rollback()
        raise

    finally:
        conn.close()

def create_fresh_database():
    """Create a fresh database with new schema - recommended approach."""
    print("Creating fresh database with new schema...")

    # Backup existing database
    if os.path.exists(DB_PATH):
        backup_path = DB_PATH.replace('.db', '_backup.db')
        os.rename(DB_PATH, backup_path)
        print(f"Existing database backed up to: {backup_path}")

    # Let the app create new tables with updated schema
    from app.database import create_tables
    create_tables()
    print("Fresh database created with new schema")

if __name__ == "__main__":
    print("Database Migration Options:")
    print("1. Migrate existing database (modifies current patient data)")
    print("2. Create fresh database (backs up old, creates new)")
    print("3. Exit")

    choice = input("Select option (1/2/3): ")

    if choice == "1":
        migrate_database()
    elif choice == "2":
        create_fresh_database()
    else:
        print("Migration cancelled")