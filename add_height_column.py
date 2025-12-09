"""
Migration script to add height column to patients table
Run this once to update the database schema
"""

import sqlite3
import os

# Get the database path
db_path = os.path.join(os.path.dirname(__file__), 'medical_agent.db')

# Connect to database
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

try:
    # Check if height column exists
    cursor.execute("PRAGMA table_info(patients)")
    columns = [column[1] for column in cursor.fetchall()]
    
    if 'height' not in columns:
        print("Adding 'height' column to patients table...")
        cursor.execute("ALTER TABLE patients ADD COLUMN height VARCHAR(50)")
        conn.commit()
        print("✅ Successfully added 'height' column!")
    else:
        print("ℹ️  'height' column already exists, skipping migration.")
        
except Exception as e:
    print(f"❌ Error during migration: {e}")
    conn.rollback()
finally:
    conn.close()

print("\n✅ Migration complete!")
