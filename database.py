# database.py - Complete working version with all columns
import sqlite3
import os
from datetime import datetime

DATABASE_PATH = 'linkage.db'

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize database tables with all required columns"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Users table with all required columns
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT,
            role TEXT DEFAULT 'clerk',
            is_active BOOLEAN DEFAULT 1,
            is_verified BOOLEAN DEFAULT 0,
            email_verified_at TIMESTAMP,
            created_at TIMESTAMP,
            last_login TIMESTAMP
        )
    ''')
        # Match results table - store full candidate data
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            matched_record_id INTEGER,
            match_score REAL,
            rank INTEGER,
            matched_hh_id TEXT,
            candidate_data TEXT,  -- NEW: Store full candidate record as JSON
            status TEXT DEFAULT 'pending',  -- pending, confirmed, rejected
            notes TEXT,
            FOREIGN KEY (session_id) REFERENCES match_sessions(id)
        )
    ''')
    
   
    # Email verification tokens table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS email_verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            email TEXT NOT NULL,
            otp_code TEXT NOT NULL,
            created_at TIMESTAMP,
            expires_at TIMESTAMP,
            is_used BOOLEAN DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Master dataset table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS master_dataset (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            upload_date TIMESTAMP,
            uploaded_by INTEGER,
            record_count INTEGER,
            is_active BOOLEAN DEFAULT 1,
            FOREIGN KEY (uploaded_by) REFERENCES users(id)
        )
    ''')
    
    # Person records table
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
            hh_id TEXT,
            FOREIGN KEY (dataset_id) REFERENCES master_dataset(id)
        )
    ''')
    
    # Match sessions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_date TIMESTAMP,
            user_id INTEGER,
            patient_first_name TEXT,
            patient_middle_name TEXT,
            patient_last_name TEXT,
            search_data TEXT,
            status TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Match results table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS match_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            matched_record_id INTEGER,
            match_score REAL,
            rank INTEGER,
            matched_hh_id TEXT,
            FOREIGN KEY (session_id) REFERENCES match_sessions(id)
        )
    ''')
    
    # Confirmed matches table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS confirmed_matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER,
            matched_data TEXT,
            notes TEXT,
            confirmation_date TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES match_sessions(id)
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ Database initialized with all tables")