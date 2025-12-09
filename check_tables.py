import sqlite3
import os

DB_PATH = "medical_agent.db"

def check_tables():
    if not os.path.exists(DB_PATH):
        print("DB not found")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall()]
    
    print("Tables found:", tables)
    
    if "patient_interval_summaries" in tables:
        print("SUCCESS: patient_interval_summaries table exists.")
    else:
        print("ERROR: patient_interval_summaries table MISSING.")

    conn.close()

if __name__ == "__main__":
    check_tables()
