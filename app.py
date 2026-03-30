# app.py
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
import pandas as pd
import os
import json
from werkzeug.utils import secure_filename
from datetime import datetime
import sqlite3
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Import our modules
from matcher import RecordMatcher
from database import init_db, get_db
import auth

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-key-change-this')
app.config['UPLOAD_FOLDER'] = 'data/uploads'
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024

# Initialize authentication
auth.init_auth(app)
app.register_blueprint(auth.auth_bp, url_prefix='/auth')

# Create necessary folders
os.makedirs('data/uploads', exist_ok=True)
os.makedirs('data/master', exist_ok=True)
os.makedirs('data/exports', exist_ok=True)
os.makedirs('templates', exist_ok=True)
os.makedirs('static/css', exist_ok=True)
os.makedirs('static/js', exist_ok=True)

# Initialize database
init_db()

# Global variable for master data
master_df = None
matcher = None

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'csv', 'xlsx', 'xls'}

def create_default_admin():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE username = 'admin'")
    if not cursor.fetchone():
        from auth import create_user
        create_user('admin', 'admin@example.com', 'admin123', 'System Administrator', 'admin')
        print("✅ Default admin user created (username: admin, password: admin123)")
    conn.close()

create_default_admin()

@app.route('/')
def index():
    if current_user.is_authenticated:
        # If user is logged in but no dataset, go to upload
        if not session.get('dataset_loaded') or matcher is None:
            return redirect(url_for('upload'))
        return render_template('index.html', app_name="HDSS-HHR Linkage")
    return redirect(url_for('auth.login'))

@app.route('/debug-session')
@login_required
def debug_session():
    """Debug route to check session and globals"""
    return jsonify({
        'session_dataset_loaded': session.get('dataset_loaded'),
        'session_dataset_name': session.get('dataset_name'),
        'session_record_count': session.get('record_count'),
        'matcher_exists': matcher is not None,
        'master_df_exists': master_df is not None,
        'master_df_shape': master_df.shape if master_df is not None else None
    })

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    global master_df, matcher
    
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(request.url)
        
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            try:
                if filename.endswith('.csv'):
                    master_df = pd.read_csv(filepath)
                else:
                    master_df = pd.read_excel(filepath)
                
                # Initialize matcher
                matcher = RecordMatcher(master_df)
                
                # Save to database
                conn = get_db()
                cursor = conn.cursor()
                cursor.execute(
                    'INSERT INTO master_dataset (filename, upload_date, uploaded_by, record_count) VALUES (?, ?, ?, ?)',
                    (filename, datetime.now(), current_user.id, len(master_df))
                )
                dataset_id = cursor.lastrowid
                
                sample_size = min(100, len(master_df))
                sample_df = master_df.head(sample_size)
                
                for _, row in sample_df.iterrows():
                    cursor.execute('''
                        INSERT INTO person_records 
                        (dataset_id, first_name, middle_name, last_name, father_first, 
                         father_middle, father_last, individual_id, mother_id, head_id,
                         latitude, longitude, kebele, cluster, hh_id)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        dataset_id,
                        row.get('first_name', ''),
                        row.get('middle_name', ''),
                        row.get('last_name', ''),
                        row.get('father_first', ''),
                        row.get('father_middle', ''),
                        row.get('father_last', ''),
                        row.get('individual_id', ''),
                        row.get('mother_id', ''),
                        row.get('head_id', ''),
                        row.get('latitude', None),
                        row.get('longitude', None),
                        row.get('kebele', ''),
                        row.get('clusterid', ''),
                        row.get('hh_id', '')
                    ))
                
                conn.commit()
                conn.close()
                
                columns = list(master_df.columns)
                
                # CRITICAL: Set session variables
                session['dataset_loaded'] = True
                session['dataset_name'] = filename
                session['record_count'] = len(master_df)
                session['preview_data'] = sample_df.head(10).to_dict('records')
                session['preview_columns'] = columns
                
                print(f"✅ Session set: dataset_loaded={session['dataset_loaded']}")
                print(f"✅ Records loaded: {len(master_df)}")
                print(f"✅ Matcher initialized: {matcher is not None}")
                
                flash(f'✅ Successfully loaded {len(master_df)} records!', 'success')
                return redirect(url_for('preview_data'))
                
            except Exception as e:
                print(f"❌ Error loading file: {e}")
                flash(f'❌ Error loading file: {str(e)}', 'danger')
                return redirect(request.url)
    
    return render_template('upload.html')

@app.route('/preview')
@login_required
def preview_data():
    if not session.get('dataset_loaded'):
        flash('No dataset loaded. Please upload a file first.')
        return redirect(url_for('upload'))
    
    return render_template('preview.html',
                         filename=session.get('dataset_name'),
                         record_count=session.get('record_count'),
                         columns=session.get('preview_columns', []),
                         data=session.get('preview_data', []))

@app.route('/search', methods=['GET', 'POST'])
@login_required
def search():
    print(f"\n{'='*50}")
    print(f"SEARCH PAGE ACCESSED - Method: {request.method}")
    print(f"Session dataset_loaded: {session.get('dataset_loaded')}")
    print(f"Matcher exists: {matcher is not None}")
    print(f"{'='*50}")
    
    # Check if dataset is loaded
    if not session.get('dataset_loaded'):
        flash('Please upload a master dataset first', 'warning')
        return redirect(url_for('upload'))
    
    # Also check if matcher exists
 
    if matcher is None:
        flash('Dataset not loaded properly. Please upload again.', 'warning')
        session['dataset_loaded'] = False
        return redirect(url_for('upload'))
    
    print(f"Dataset loaded: {session.get('dataset_name')} with {session.get('record_count')} records")
    
    if request.method == 'POST':
        print("\n📝 FORM SUBMITTED - Processing search...")
        
        patient_data = {
            'first_name': request.form.get('first_name', '').strip(),
            'middle_name': request.form.get('middle_name', '').strip(),
            'last_name': request.form.get('last_name', '').strip(),
            'father_first': request.form.get('father_first', '').strip(),
            'father_middle': request.form.get('father_middle', '').strip(),
            'father_last': request.form.get('father_last', '').strip(),
            'kebele': request.form.get('kebele', '').strip(),
            'cluster': request.form.get('cluster', '').strip(),
        }
        
        lat = request.form.get('latitude', '')
        lon = request.form.get('longitude', '')
        if lat and lon:
            try:
                patient_data['latitude'] = float(lat)
                patient_data['longitude'] = float(lon)
            except:
                pass
        
        print(f"Searching for: {patient_data['first_name']} {patient_data['last_name']}")
        
        try:
            candidates = matcher.find_candidates(patient_data)
            print(f"Found {len(candidates)} candidates")
            
            if not candidates:
                flash('No matches found. Try different search terms.', 'info')
                return render_template('search.html')
            
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO match_sessions 
                (session_date, user_id, patient_first_name, patient_middle_name, 
                 patient_last_name, search_data, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                datetime.now(),
                current_user.id,
                patient_data['first_name'],
                patient_data['middle_name'],
                patient_data['last_name'],
                json.dumps(patient_data),
                'pending'
            ))
            session_id = cursor.lastrowid
            print(f"Session ID: {session_id}")
            
            # Store FULL candidate data as JSON with SAFE handling
            for idx, cand in enumerate(candidates[:5]):
                # SAFE: Check if cand exists and has 'record'
                if cand is None:
                    print(f"⚠️ Candidate {idx} is None, skipping")
                    continue
                
                # SAFE: Get record or empty dict
                record = cand.get('record', {}) if isinstance(cand, dict) else {}
                
                # SAFE: Get hh_id with fallback
                hh_id = record.get('hh_id', '') if isinstance(record, dict) else ''
                
                # SAFE: Get score with fallback
                score = cand.get('score', 0) if isinstance(cand, dict) else 0
                
                # SAFE: Store the entire candidate record as JSON
                try:
                    candidate_json = json.dumps(record) if record else '{}'
                except:
                    candidate_json = '{}'
                    print(f"⚠️ Failed to serialize candidate {idx}")
                
                cursor.execute('''
                    INSERT INTO match_results 
                    (session_id, matched_record_id, match_score, rank, matched_hh_id, candidate_data, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    session_id,
                    idx + 1,
                    score,
                    idx + 1,
                    hh_id,
                    candidate_json,
                    'pending'
                ))
            
            conn.commit()
            conn.close()
            
            print(f"✅ Search complete - Redirecting to results page")
            return render_template('results.html', 
                                 candidates=candidates, 
                                 patient_data=patient_data,
                                 session_id=session_id)
                                 
        except Exception as e:
            print(f"❌ Error during search: {e}")
            import traceback
            traceback.print_exc()
            flash(f'Error: {str(e)}', 'danger')
            return render_template('search.html')
    
    print("GET request - displaying search form")
    return render_template('search.html')

@app.route('/get_household/<hh_id>')
@login_required
def get_household(hh_id):
    """Get all members of a household by HH_ID"""
    global master_df
    
    if master_df is None:
        return jsonify({'error': 'No dataset loaded'}), 404
    
    try:
        household_members = master_df[master_df['hh_id'] == hh_id]
        
        if household_members.empty:
            return jsonify({'error': f'No household found with HH_ID: {hh_id}'}), 404
        
        members = []
        for _, row in household_members.iterrows():
            member = {
                'individual_id': row.get('individual_id', ''),
                'first_name': row.get('first_name', ''),
                'middle_name': row.get('middle_name', ''),
                'last_name': row.get('last_name', ''),
                'father_first': row.get('father_first', ''),
                'father_last': row.get('father_last', ''),
                'age': row.get('age', ''),
                'gender': row.get('gender', ''),
                'relation_to_head': row.get('relation_to_head', ''),
                'kebele': row.get('kebele', ''),
                'cluster': row.get('clusterid', '')
            }
            members.append(member)
        
        return jsonify({
            'success': True,
            'hh_id': hh_id,
            'total_members': len(members),
            'members': members
        })
        
    except Exception as e:
        print(f"Error getting household: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/confirm_match', methods=['POST'])
@login_required
def confirm_match():
    """Confirm a selected match"""
    try:
        data = request.get_json()
        session_id = data.get('session_id')
        record_data = data.get('record_data')
        notes = data.get('notes', '')
        
        print(f"✅ Confirming match - Session: {session_id}")
        print(f"   Record: {record_data}")
        
        conn = get_db()
        cursor = conn.cursor()
        
        # Update session status
        cursor.execute('''
            UPDATE match_sessions SET status = 'matched' WHERE id = ?
        ''', (session_id,))
        
        # Update the specific match result (rank 1) as confirmed
        cursor.execute('''
            UPDATE match_results 
            SET status = 'confirmed', notes = ?
            WHERE session_id = ? AND rank = 1
        ''', (notes, session_id))
        
        # Save the confirmed match details
        cursor.execute('''
            INSERT INTO confirmed_matches (session_id, matched_data, notes, confirmation_date)
            VALUES (?, ?, ?, ?)
        ''', (session_id, json.dumps(record_data), notes, datetime.now()))
        
        conn.commit()
        conn.close()
        
        # Get household ID from record
        household_id = record_data.get('hh_id', '')
        
        return jsonify({'success': True, 'household_id': household_id})
        
    except Exception as e:
        print(f"❌ Error confirming match: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})

@app.route('/no_match', methods=['POST'])
@login_required
def no_match():
    data = request.json
    session_id = data.get('session_id')
    notes = data.get('notes', '')
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        UPDATE match_sessions SET status = 'no_match' WHERE id = ?
    ''', (session_id,))
    
    cursor.execute('''
        INSERT INTO confirmed_matches (session_id, notes, confirmation_date)
        VALUES (?, ?, ?)
    ''', (session_id, notes, datetime.now()))
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True})

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    cursor = conn.cursor()
    
    # Get real stats from actual DataFrame
    global master_df
    
    if master_df is not None:
        total_records = len(master_df)
    else:
        total_records = 0
    
    cursor.execute('SELECT COUNT(*) FROM match_sessions WHERE status = "matched"')
    result = cursor.fetchone()
    total_matches = result[0] if result and result[0] else 0
    
    cursor.execute('SELECT COUNT(*) FROM match_sessions WHERE status = "pending"')
    result = cursor.fetchone()
    pending_review = result[0] if result and result[0] else 0
    
    if total_records > 0:
        match_rate = round((total_matches / total_records * 100), 1)
    else:
        match_rate = 0
    
    # Get recent activity with proper HDSS match name
    cursor.execute('''
        SELECT 
            ms.patient_first_name || ' ' || ms.patient_middle_name || ' ' || ms.patient_last_name as hhr_name,
            ms.session_date,
            json_extract(cm.matched_data, '$.first_name') || ' ' || 
            json_extract(cm.matched_data, '$.middle_name') || ' ' || 
            json_extract(cm.matched_data, '$.last_name') as matched_name,
            json_extract(cm.matched_data, '$.hh_id') as household_id,
            mr.match_score,
            cm.confirmation_date
        FROM match_sessions ms
        LEFT JOIN confirmed_matches cm ON ms.id = cm.session_id
        LEFT JOIN match_results mr ON ms.id = mr.session_id AND mr.rank = 1
        WHERE ms.status = 'matched'
        ORDER BY cm.confirmation_date DESC
        LIMIT 10
    ''')
    
    recent_activity = cursor.fetchall()
    conn.close()
    
    recent_list = []
    for row in recent_activity:
        recent_list.append({
            'hhr_name': row[0] if row[0] else '—',
            'session_date': row[1],
            'matched_name': row[2] if row[2] else '—',
            'household_id': row[3] if row[3] else '',
            'match_score': f"{row[4]:.2f}" if row[4] else '—',
            'confirmation_date': str(row[5])[:10] if row[5] else '—'
        })
    
    return render_template('dashboard.html',
                         total_records=f"{total_records:,}",
                         total_matches=f"{total_matches:,}",
                         pending_review=f"{pending_review:,}",
                         match_rate=f"{match_rate}%",
                         recent_activity=recent_list,
                         user=current_user)
@app.route('/dataset')
@login_required
def dataset_management():
    """Dataset management page"""
    return render_template('dataset.html')
@app.route('/export_household/<hh_id>')
@login_required
def export_household(hh_id):
    global master_df
    
    if master_df is None:
        return jsonify({'success': False, 'error': 'No dataset loaded'})
    
    household_members = master_df[master_df['hh_id'] == hh_id]
    
    if len(household_members) == 0:
        return jsonify({'success': False, 'error': 'Household not found'})
    
    filename = f"household_{hh_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    filepath = os.path.join('data/exports', filename)
    household_members.to_csv(filepath, index=False)
    
    return jsonify({'success': True, 'filename': filename})
@app.route('/pending-reviews')
@login_required
def pending_reviews():
    """View all pending matches that need review"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Get all pending match sessions with their top candidate
    cursor.execute('''
        SELECT 
            ms.id as session_id,
            ms.session_date,
            ms.user_id,
            u.username as operator_name,
            ms.patient_first_name,
            ms.patient_middle_name,
            ms.patient_last_name,
            ms.search_data,
            ms.status,
            (
                SELECT match_score FROM match_results 
                WHERE session_id = ms.id AND status = 'pending'
                ORDER BY rank LIMIT 1
            ) as top_score,
            (
                SELECT json_extract(candidate_data, '$.first_name') || ' ' || 
                       json_extract(candidate_data, '$.middle_name') || ' ' || 
                       json_extract(candidate_data, '$.last_name')
                FROM match_results 
                WHERE session_id = ms.id AND status = 'pending'
                ORDER BY rank LIMIT 1
            ) as suggested_match_name,
            (
                SELECT json_extract(candidate_data, '$.hh_id')
                FROM match_results 
                WHERE session_id = ms.id AND status = 'pending'
                ORDER BY rank LIMIT 1
            ) as suggested_hh_id
        FROM match_sessions ms
        LEFT JOIN users u ON ms.user_id = u.id
        WHERE ms.status = 'pending'
        ORDER BY ms.session_date DESC
    ''')
    
    pending_sessions = cursor.fetchall()
    conn.close()
    
    pending_list = []
    for row in pending_sessions:
        try:
            search_data = json.loads(row[7]) if row[7] else {}
        except:
            search_data = {}
        
        pending_list.append({
            'session_id': row[0],
            'session_date': row[1],
            'operator_name': row[3] or 'Unknown',
            'patient_name': f"{row[4]} {row[5]} {row[6]}".strip() or '—',
            'search_data': search_data,
            'top_score': f"{row[9]:.2f}" if row[9] else '—',
            'suggested_match': row[10] or '—',
            'suggested_hh_id': row[11] or '—',
            'status': row[8]
        })
    
    return render_template('pending_reviews.html', 
                         pending_sessions=pending_list,
                         total_pending=len(pending_list))
@app.route('/review-session/<int:session_id>')
@login_required
def review_session(session_id):
    """Review a specific pending match session"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Get session details
    cursor.execute('''
        SELECT ms.*, u.username as operator_name
        FROM match_sessions ms
        LEFT JOIN users u ON ms.user_id = u.id
        WHERE ms.id = ?
    ''', (session_id,))
    
    session_data = cursor.fetchone()
    
    if not session_data:
        flash('Session not found', 'danger')
        return redirect(url_for('pending_reviews'))
    
    # Get match results - LOAD THE STORED CANDIDATE DATA
    cursor.execute('''
        SELECT mr.* 
        FROM match_results mr
        WHERE mr.session_id = ?
        ORDER BY mr.rank
    ''', (session_id,))
    
    matches = cursor.fetchall()
    conn.close()
    
    # Parse patient data
    try:
        patient_data = json.loads(session_data['search_data']) if session_data['search_data'] else {}
    except:
        patient_data = {}
    
    # Build candidates from stored JSON data
    candidates = []
    for match in matches:
        # Parse the stored candidate data
        try:
            record_data = json.loads(match['candidate_data']) if match['candidate_data'] else {}
        except:
            record_data = {}
        
        candidates.append({
            'rank': match['rank'],
            'score': match['match_score'],
            'record': record_data,
            'status': match['status']
        })
    
    return render_template('review_session.html',
                         session_id=session_id,
                         patient_data=patient_data,
                         candidates=candidates,
                         session_date=session_data['session_date'],
                         operator_name=session_data['operator_name'])
@app.route('/reject_match', methods=['POST'])
@login_required
def reject_match():
    """Reject a specific match candidate"""
    data = request.json
    session_id = data.get('session_id')
    rank = data.get('rank')
    notes = data.get('notes', '')
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Update the specific match result as rejected
    cursor.execute('''
        UPDATE match_results 
        SET status = 'rejected', notes = ?
        WHERE session_id = ? AND rank = ?
    ''', (notes, session_id, rank))
    
    # Check if all matches for this session are processed
    cursor.execute('''
        SELECT COUNT(*) FROM match_results 
        WHERE session_id = ? AND status = 'pending'
    ''', (session_id,))
    
    pending_count = cursor.fetchone()[0]
    
    # If no more pending matches, mark session as reviewed
    if pending_count == 0:
        cursor.execute('''
            UPDATE match_sessions SET status = 'reviewed' WHERE id = ?
        ''', (session_id,))
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True})
@app.route('/household/<hh_id>')
@login_required
def view_household(hh_id):
    global master_df
    
    if master_df is None:
        flash('No dataset loaded', 'danger')
        return redirect(url_for('upload'))
    
    print(f"🏠 Viewing household: {hh_id}")
    
    household_members = master_df[master_df['hh_id'] == hh_id]
    
    if household_members.empty:
        flash(f'No household found with ID: {hh_id}', 'warning')
        return redirect(url_for('dashboard'))
    
    members = household_members.to_dict('records')
    
    head = None
    for member in members:
        if member.get('relation_to_head') == 'head':
            head = member
            break
    
    if not head and members:
        head = members[0]
    
    print(f"   Found {len(members)} members")
    
    return render_template('household.html', 
                         hh_id=hh_id, 
                         members=members, 
                         head=head,
                         total_members=len(members))

@app.route('/export/<int:session_id>')
@login_required
def export_match(session_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT ms.*, cm.* 
        FROM match_sessions ms
        LEFT JOIN confirmed_matches cm ON ms.id = cm.session_id
        WHERE ms.id = ?
    ''', (session_id,))
    
    result = cursor.fetchone()
    conn.close()
    
    if result:
        export_data = {
            'Session_ID': session_id,
            'Session_Date': result[1],
            'User_ID': result[2],
            'Patient_Name': f"{result[3]} {result[4]} {result[5]}",
            'Status': result[7],
            'Notes': result[11] if len(result) > 11 else ''
        }
        
        df = pd.DataFrame([export_data])
        
        filename = f"match_export_{session_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        filepath = os.path.join('data/exports', filename)
        df.to_csv(filepath, index=False)
        
        return jsonify({'success': True, 'filename': filename})
    
    return jsonify({'success': False, 'error': 'Session not found'})

@app.route('/clear_dataset', methods=['POST'])
@login_required
def clear_dataset():
    global master_df, matcher
    
    try:
        master_df = None
        matcher = None
        
        session.pop('dataset_loaded', None)
        session.pop('dataset_name', None)
        session.pop('record_count', None)
        session.pop('preview_data', None)
        session.pop('preview_columns', None)
        
        print("✅ Dataset cleared successfully")
        return jsonify({'success': True})
        
    except Exception as e:
        print(f"❌ Error clearing dataset: {e}")
        return jsonify({'success': False, 'error': str(e)})
    
if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=5000)