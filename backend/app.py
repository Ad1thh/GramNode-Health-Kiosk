"""
GramNode — Main Application Server
====================================

Flask + SocketIO server that ties together:
  • Serial Listener  → reads ESP32 data from COM port
  • Database          → offline-first SQLite storage
  • Triage Engine     → MEWS + Trend Analysis
  • WebSocket Push    → real-time dashboard updates
  • REST API          → dashboard data endpoints

Usage:
  python app.py              # auto-detect COM port
  python app.py COM3         # specify COM port manually
"""

import os
import sys
import json
from datetime import datetime, timedelta

from flask import Flask, render_template, jsonify, request
from flask_socketio import SocketIO, emit

from database import (
    init_db, get_or_create_patient, record_visit,
    get_patient_history, get_last_n_visits, get_all_patients,
    get_stats, update_patient, get_pending_sync_count, get_connection,
)
from triage import run_triage
from predictor import get_questions, predict_conditions
from serial_listener import SerialListener


# ══════════════════════════════════════════════════════════
#  APP SETUP
# ══════════════════════════════════════════════════════════

app = Flask(__name__,
            template_folder=os.path.join(os.path.dirname(__file__), '..', 'templates'),
            static_folder=os.path.join(os.path.dirname(__file__), '..', 'static'))
app.config['SECRET_KEY'] = 'gramnode-kiosk-2026'
socketio = SocketIO(app, cors_allowed_origins="*")

serial_listener = None


# ══════════════════════════════════════════════════════════
#  CORE PIPELINE
# ══════════════════════════════════════════════════════════

def process_scan(data):
    """
    Central processing pipeline triggered by every RFID scan.

    Two modes:
      - mode='manual': Arduino sent UID only. Notify kiosk to collect vitals.
      - mode='full':   Vitals included (future sensor mode). Process immediately.
    """
    uid = data['uid']
    mode = data.get('mode', 'full')

    # Get or register patient
    patient = get_or_create_patient(uid)
    is_new = (patient['name'] == 'Unregistered')

    if mode == 'manual':
        # UID-only scan: notify kiosk to collect vitals from the user
        payload = {
            'patient': patient,
            'is_new': is_new,
            'uid': uid,
            'timestamp': datetime.now().isoformat(),
        }
        socketio.emit('uid_scanned', payload)
        print(f"\n📡 RFID scanned: UID={uid} | {'NEW patient' if is_new else patient['name']}")
        print(f"   → Waiting for vitals input from kiosk...")
        return payload

    # Full mode: process vitals immediately
    return _process_full_scan(uid, patient, data)


def _process_full_scan(uid, patient, data):
    """Process a scan that includes vitals data.

    If the patient is unregistered, send vitals along with uid_scanned
    so the kiosk can register first, then auto-process vitals.
    """
    is_new = (patient['name'] == 'Unregistered')

    vitals = {
        'heart_rate':  data.get('heart_rate', 0),
        'temperature': data.get('temperature', 0),
        'spo2':        data.get('spo2', 0),
        'device':      data.get('device', 'unknown'),
    }

    if is_new:
        # New patient: send to registration with pending vitals
        payload = {
            'patient': patient,
            'is_new': True,
            'uid': uid,
            'pending_vitals': vitals,
            'timestamp': datetime.now().isoformat(),
        }
        socketio.emit('uid_scanned', payload)
        print(f"\n📡 New card scanned: UID={uid} | Waiting for registration...")
        return payload

    # Known patient: process vitals immediately
    previous_visits = get_last_n_visits(patient['id'], n=3)
    triage_result = run_triage(vitals, previous_visits)
    visit_id = record_visit(patient['id'], vitals, triage_result)

    result = {
        'patient':   patient,
        'vitals':    vitals,
        'triage':    triage_result,
        'visit_id':  visit_id,
        'timestamp': datetime.now().isoformat(),
        'history':   get_patient_history(patient['id'], limit=10),
    }

    socketio.emit('new_scan', result)
    _log_triage_result(patient, uid, triage_result)
    return result


def _log_triage_result(patient, uid, triage):
    """Pretty-print triage result to console."""
    level = triage['risk_level']
    name  = patient.get('name', 'Unknown')
    mews  = triage['mews_score']

    icons = {'RED': '🔴', 'YELLOW': '🟡', 'GREEN': '🟢'}
    labels = {'RED': 'CRITICAL', 'YELLOW': 'OBSERVE', 'GREEN': 'ROUTINE'}

    print(f"\n{icons.get(level, '⚪')} {labels.get(level, level)} — "
          f"{name} (UID: {uid}) | MEWS: {mews}")

    if triage.get('escalated'):
        print("   ↑ Escalated from GREEN due to trend deterioration")

    for detail in triage.get('trend_details', []):
        print(f"   {detail}")


# ══════════════════════════════════════════════════════════
#  REST API ROUTES
# ══════════════════════════════════════════════════════════

@app.route('/')
def dashboard():
    """Serve the admin/stakeholder dashboard."""
    return render_template('dashboard.html')


@app.route('/kiosk')
def kiosk():
    """Serve the patient-facing kiosk UI."""
    return render_template('kiosk.html')


@app.route('/api/stats')
def api_stats():
    """Dashboard aggregate statistics."""
    return jsonify(get_stats())


@app.route('/api/patients')
def api_patients():
    """List all registered patients with latest visit info."""
    return jsonify(get_all_patients())


@app.route('/api/patient/<uid>')
def api_patient(uid):
    """Get patient details + full visit history."""
    patient = get_or_create_patient(uid)
    history = get_patient_history(patient['id'])
    return jsonify({'patient': patient, 'history': history})


@app.route('/api/patient/<uid>/update', methods=['POST'])
def api_update_patient(uid):
    """Update patient demographics (name, age, gender, village)."""
    data = request.json
    update_patient(
        uid,
        name=data.get('name'),
        age=data.get('age'),
        gender=data.get('gender'),
        village=data.get('village'),
    )
    return jsonify({'status': 'updated'})


@app.route('/api/patient/<uid>/delete', methods=['DELETE'])
def api_delete_patient(uid):
    """Delete a patient and all their visit records."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM patients WHERE uid = ?", (uid,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({'error': 'Patient not found'}), 404

    patient_id = row[0]
    cursor.execute("DELETE FROM sync_log WHERE visit_id IN (SELECT id FROM visits WHERE patient_id = ?)", (patient_id,))
    cursor.execute("DELETE FROM visits WHERE patient_id = ?", (patient_id,))
    cursor.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'deleted', 'uid': uid})


@app.route('/api/simulate', methods=['POST'])
def api_simulate():
    """Simulate an RFID scan (manual mode — UID only)."""
    data = request.json
    if not data or 'uid' not in data:
        return jsonify({'error': 'uid is required'}), 400

    scan_data = {
        'uid':    data['uid'],
        'mode':   data.get('mode', 'manual'),
        'device': 'simulator',
    }

    # If vitals are included, use full mode
    if 'heart_rate' in data:
        scan_data['mode'] = 'full'
        scan_data['heart_rate']  = data['heart_rate']
        scan_data['temperature'] = data['temperature']
        scan_data['spo2']        = data['spo2']

    result = process_scan(scan_data)
    return jsonify(result)


@app.route('/api/process_vitals', methods=['POST'])
def api_process_vitals():
    """
    Process manually entered vitals for a scanned patient.
    Called by the kiosk after the health worker enters readings.

    POST JSON: {"uid": "...", "heart_rate": 78, "temperature": 98.6, "spo2": 97}
    """
    data = request.json
    if not data or 'uid' not in data:
        return jsonify({'error': 'uid is required'}), 400

    uid = data['uid']
    patient = get_or_create_patient(uid)

    result = _process_full_scan(uid, patient, {
        'heart_rate':  float(data.get('heart_rate', 0)),
        'temperature': float(data.get('temperature', 0)),
        'spo2':        float(data.get('spo2', 0)),
        'device':      'manual-entry',
    })

    return jsonify(result)


@app.route('/api/symptom_questions', methods=['POST'])
def api_symptom_questions():
    """
    Get relevant symptom questions based on the patient's vitals.
    POST JSON: {"heart_rate": 110, "temperature": 102.5, "spo2": 94}
    """
    data = request.json
    if not data:
        return jsonify({'error': 'vitals required'}), 400

    vitals = {
        'heart_rate':  float(data.get('heart_rate', 0)),
        'temperature': float(data.get('temperature', 0)),
        'spo2':        float(data.get('spo2', 100)),
    }
    questions = get_questions(vitals)
    return jsonify({'questions': questions})


@app.route('/api/predict', methods=['POST'])
def api_predict():
    """
    Predict likely conditions from vitals + reported symptoms.
    POST JSON: {
        "heart_rate": 110, "temperature": 102.5, "spo2": 94,
        "symptoms": {"fever": true, "headache": true, "cough": false}
    }
    """
    data = request.json
    if not data or 'symptoms' not in data:
        return jsonify({'error': 'vitals and symptoms required'}), 400

    vitals = {
        'heart_rate':  float(data.get('heart_rate', 0)),
        'temperature': float(data.get('temperature', 0)),
        'spo2':        float(data.get('spo2', 100)),
    }
    predictions = predict_conditions(vitals, data['symptoms'])
    return jsonify({'predictions': predictions})


@app.route('/api/sync/status')
def api_sync_status():
    """Cloud sync status."""
    return jsonify({
        'pending': get_pending_sync_count(),
        'online':  False,  # TODO: connectivity check
    })


# ══════════════════════════════════════════════════════════
#  WEBSOCKET EVENTS
# ══════════════════════════════════════════════════════════

@socketio.on('connect')
def handle_connect():
    print("[WS] Dashboard client connected")
    emit('status', {'message': 'Connected to GramNode Hub'})


@socketio.on('request_stats')
def handle_stats_request():
    emit('stats_update', get_stats())


# ══════════════════════════════════════════════════════════
#  DEMO DATA SEEDER
# ══════════════════════════════════════════════════════════

def seed_demo_data():
    """
    Pre-populate with realistic demo patients for live presentation.
    Each patient tells a different clinical story:
      - Lakshmi:  Stable (GREEN)
      - Rajesh:   Slowly worsening (→ YELLOW via trend)
      - Anita:    Rapidly deteriorating (→ RED)
      - Meena:    Single visit (no trend data)
      - Mohammad: Critical on latest visit (RED)
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM patients")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return  # Already seeded

    print("[SEED] Populating demo data...")

    demo_patients = [
        {
            'uid': 'A1B2C3D4', 'name': 'Lakshmi Devi', 'age': 34,
            'gender': 'F', 'village': 'Rampur',
            'visits': [
                {'hr': 72, 'temp': 98.2, 'spo2': 98, 'days_ago': 14},
                {'hr': 75, 'temp': 98.5, 'spo2': 97, 'days_ago': 7},
                {'hr': 78, 'temp': 98.6, 'spo2': 97, 'days_ago': 0},
            ],
        },
        {
            'uid': 'E5F6A7B8', 'name': 'Rajesh Kumar', 'age': 45,
            'gender': 'M', 'village': 'Sitapur',
            'visits': [
                {'hr': 80, 'temp': 98.8, 'spo2': 96, 'days_ago': 21},
                {'hr': 88, 'temp': 99.5, 'spo2': 94, 'days_ago': 10},
                {'hr': 95, 'temp': 100.2, 'spo2': 93, 'days_ago': 3},
            ],
        },
        {
            'uid': 'C9D0E1F2', 'name': 'Anita Sharma', 'age': 28,
            'gender': 'F', 'village': 'Govindpur',
            'visits': [
                {'hr': 70, 'temp': 98.4,  'spo2': 99, 'days_ago': 30},
                {'hr': 82, 'temp': 99.8,  'spo2': 95, 'days_ago': 15},
                {'hr': 110, 'temp': 101.5, 'spo2': 90, 'days_ago': 1},
            ],
        },
        {
            'uid': 'D3E4F5A6', 'name': 'Meena Kumari', 'age': 52,
            'gender': 'F', 'village': 'Rampur',
            'visits': [
                {'hr': 68, 'temp': 97.8, 'spo2': 97, 'days_ago': 7},
            ],
        },
        {
            'uid': 'B7C8D9E0', 'name': 'Mohammad Irfan', 'age': 61,
            'gender': 'M', 'village': 'Aligarh',
            'visits': [
                {'hr': 76,  'temp': 98.0,  'spo2': 96, 'days_ago': 28},
                {'hr': 78,  'temp': 98.2,  'spo2': 96, 'days_ago': 14},
                {'hr': 105, 'temp': 102.8, 'spo2': 87, 'days_ago': 0},
            ],
        },
    ]

    now = datetime.now()

    for p in demo_patients:
        reg_date = now - timedelta(days=max(v['days_ago'] for v in p['visits']) + 1)
        cursor.execute(
            "INSERT INTO patients (uid, name, age, gender, village, registered_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (p['uid'], p['name'], p['age'], p['gender'], p['village'], reg_date.isoformat())
        )
        patient_id = cursor.lastrowid

        for v in p['visits']:
            visit_time = now - timedelta(days=v['days_ago'])
            vitals = {'heart_rate': v['hr'], 'temperature': v['temp'], 'spo2': v['spo2']}
            triage = run_triage(vitals)

            cursor.execute('''
                INSERT INTO visits
                (patient_id, heart_rate, temperature, spo2,
                 mews_score, risk_level,
                 hr_trend, temp_trend, spo2_trend, trend_alert,
                 device, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                patient_id, v['hr'], v['temp'], v['spo2'],
                triage['mews_score'], triage['risk_level'],
                triage.get('hr_trend'), triage.get('temp_trend'),
                triage.get('spo2_trend'), triage.get('trend_alert'),
                'seed-data', visit_time.isoformat(),
            ))

            visit_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO sync_log (visit_id, status) VALUES (?, 'pending')",
                (visit_id,)
            )

    conn.commit()
    conn.close()
    print(f"[SEED] {len(demo_patients)} demo patients loaded.")


# ══════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════

if __name__ == '__main__':
    # Initialize database
    init_db()

    # Start serial listener
    port = sys.argv[1] if len(sys.argv) > 1 else None
    serial_listener = SerialListener(port=port, callback=process_scan)

    if serial_listener.connect():
        serial_listener.start()
    else:
        print("[APP] No hardware detected. Use the kiosk simulate flow.")

    # Launch server
    print()
    print("=" * 55)
    print("  GramNode Health Kiosk v1.0")
    print("  Patient Kiosk:  http://localhost:5000/kiosk")
    print("  Admin Dashboard: http://localhost:5000/")
    print("=" * 55)
    print()

    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
