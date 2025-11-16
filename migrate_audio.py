#!/usr/bin/env python3
"""
Migration script to add audio_path columns to existing database tables.
Run this once to update your database schema for audio storage feature.
"""

import sqlite3

def migrate_database(db_path='qa.db'):
    """Add audio_path columns to questions, answers, and student_questions tables."""
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Add audio_path to questions table
        print("Adding audio_path column to questions table...")
        cursor.execute("ALTER TABLE questions ADD COLUMN audio_path VARCHAR")
        print("✓ Questions table updated")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("✓ Questions table already has audio_path column")
        else:
            raise
    
    try:
        # Add audio_path to answers table
        print("Adding audio_path column to answers table...")
        cursor.execute("ALTER TABLE answers ADD COLUMN audio_path VARCHAR")
        print("✓ Answers table updated")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("✓ Answers table already has audio_path column")
        else:
            raise
    
    try:
        # Add audio_path to student_questions table
        print("Adding audio_path column to student_questions table...")
        cursor.execute("ALTER TABLE student_questions ADD COLUMN audio_path VARCHAR")
        print("✓ Student_questions table updated")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("✓ Student_questions table already has audio_path column")
        else:
            raise
    
    conn.commit()
    conn.close()
    
    print("\n✅ Database migration completed successfully!")
    print("You can now use the audio storage feature.")

if __name__ == "__main__":
    migrate_database()
