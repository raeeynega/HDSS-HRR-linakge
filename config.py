# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# Application configuration
SECRET_KEY = os.getenv('SECRET_KEY', 'dev-key-change-this')
DEBUG = os.getenv('FLASK_ENV', 'development') == 'development'

# File paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'data', 'uploads')
MASTER_DATA_FOLDER = os.path.join(BASE_DIR, 'data', 'master')
EXPORT_FOLDER = os.path.join(BASE_DIR, 'data', 'exports')
DATABASE_PATH = os.path.join(BASE_DIR, 'linkage.db')

# Create directories if they don't exist
for folder in [UPLOAD_FOLDER, MASTER_DATA_FOLDER, EXPORT_FOLDER]:
    os.makedirs(folder, exist_ok=True)

# Your data fields (matching your Ethiopian context)
DATA_FIELDS = {
    # Personal names
    'first_name': 'First Name',
    'middle_name': 'Middle Name',
    'last_name': 'Last Name',
    
    # Father's names (for family matching)
    'father_first': "Father's First Name",
    'father_middle': "Father's Middle Name",
    'father_last': "Father's Last Name",
    
    # Identifiers
    'individual_id': 'Individual ID',
    'mother_id': 'Mother ID',
    'head_id': 'Household Head ID',
    
    # Geography
    'latitude': 'GPS Latitude',
    'longitude': 'GPS Longitude',
    'kebele': 'Kebele',
    'cluster': 'Cluster Number'
}

# Fellegi-Sunter m-probabilities (agreement probability for true matches)
M_PROBABILITIES = {
    'first_name': 0.95,
    'middle_name': 0.85,
    'last_name': 0.95,
    'father_first': 0.92,
    'father_middle': 0.80,
    'father_last': 0.92,
    'individual_id': 0.99,
    'mother_id': 0.90,
    'head_id': 0.88,
    'latitude': 0.75,
    'longitude': 0.75,
    'kebele': 0.85,
    'cluster': 0.70
}

# Matching thresholds
NAME_SIMILARITY_THRESHOLD = 0.85  # Levenshtein/Jaro-Winkler threshold
GPS_DISTANCE_THRESHOLD_METERS = 100  # Within 100 meters = match
TOP_CANDIDATES = 20  # Number of matches to show