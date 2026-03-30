# models.py
import sqlite3
import json
from datetime import datetime
from config import DATABASE_PATH

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database tables"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Table for storing master dataset info
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS master_dataset (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            upload_date TIMESTAMP,
            record_count INTEGER,
            is_active BOOLEAN DEFAULT 1
        )
    ''')
    
    # Table for storing individual records from master dataset
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS person_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dataset_id INTEGER,
            first_name TEXT,
            middle_name TEXT,
            last_name TEXT,
            father_first TEXT,
            father_middle TEXT,
            father_last TEXT,
            individual_id TEXT,
            mother_id TEXT,
            head_id TEXT,
            latitude REAL,
            longitude REAL,
            kebele TEXT,
            cluster TEXT,
            original_data TEXT,
            FOREIGN KEY (dataset_id) REFERENCES master_dataset (id)
        )
    ''')
    
    # Table for storing matching sessions
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_date TIMESTAMP,
            operator_name TEXT,
            patient_first_name TEXT,
            patient_middle_name TEXT,
            patient_last_name TEXT,
            search_data TEXT,
            status TEXT
        )
    ''')
    
    # Table for storing match results
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            matched_record_id INTEGER,
            match_score REAL,
            rank INTEGER,
            confirmed BOOLEAN DEFAULT 0,
            confirmation_date TIMESTAMP,
            notes TEXT,
            FOREIGN KEY (session_id) REFERENCES match_sessions (id),
            FOREIGN KEY (matched_record_id) REFERENCES person_records (id)
        )
    ''')
    
    conn.commit()
    conn.close()