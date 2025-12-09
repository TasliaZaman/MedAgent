import sqlite3
import os

# Path to the database
DB_PATH = "medical_agent.db"

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Columns to add: (table, column, type)
    migrations = [
        ("patient_records", "ai_summary", "TEXT"),
        ("patient_records", "prescriptions", "TEXT"),
        ("doctor_feedback", "feedback_text", "TEXT"),
    ]

    for table, col, col_type in migrations:
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
            print(f"SUCCESS: Added column '{col}' to table '{table}'")
        except sqlite3.OperationalError as e:
            if "duplicate column" in str(e):
                print(f"SKIPPING: Column '{col}' already exists in table '{table}'")
            else:
                print(f"ERROR: Could not add column '{col}' to table '{table}': {e}")

    conn.commit()
    conn.close()
    print("Migration completed.")

if __name__ == "__main__":
    migrate()
