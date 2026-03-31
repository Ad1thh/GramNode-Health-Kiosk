"""
GramNode — SQLite Database Module
===================================

Offline-first local database for patient records.
Uses WAL journal mode for better concurrent read/write access.
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gramnode.db')


def get_connection():
    """Get a database connection with row_factory for dict-like access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# ══════════════════════════════════════════════════════════
#  SCHEMA INITIALIZATION
# ══════════════════════════════════════════════════════════

def init_db():
    """Create tables and indexes if they don't exist."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS patients (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            uid           TEXT    UNIQUE NOT NULL,
            name          TEXT    DEFAULT 'Unregistered',
            age           INTEGER,
            gender        TEXT,
            village       TEXT,
            registered_at TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS visits (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id    INTEGER NOT NULL,
            heart_rate    REAL    NOT NULL,
            temperature   REAL    NOT NULL,
            spo2          REAL    NOT NULL,
            mews_score    INTEGER NOT NULL,
            risk_level    TEXT    NOT NULL,
            hr_trend      REAL,
            temp_trend    REAL,
            spo2_trend    REAL,
            trend_alert   TEXT,
            device        TEXT,
            created_at    TEXT    NOT NULL,
            FOREIGN KEY (patient_id) REFERENCES patients(id)
        );

        CREATE TABLE IF NOT EXISTS sync_log (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            visit_id  INTEGER NOT NULL,
            synced_at TEXT,
            status    TEXT    DEFAULT 'pending',
            FOREIGN KEY (visit_id) REFERENCES visits(id)
        );

        CREATE INDEX IF NOT EXISTS idx_patients_uid    ON patients(uid);
        CREATE INDEX IF NOT EXISTS idx_visits_patient   ON visits(patient_id);
        CREATE INDEX IF NOT EXISTS idx_visits_created   ON visits(created_at);
        CREATE INDEX IF NOT EXISTS idx_sync_status      ON sync_log(status);
    ''')

    conn.commit()
    conn.close()
    print("[DB] Database initialized.")


# ══════════════════════════════════════════════════════════
#  PATIENT CRUD
# ══════════════════════════════════════════════════════════

def get_or_create_patient(uid):
    """Find patient by RFID UID, or register a new one."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM patients WHERE uid = ?", (uid,))
    patient = cursor.fetchone()

    if patient is None:
        now = datetime.now().isoformat()
        cursor.execute(
            "INSERT INTO patients (uid, registered_at) VALUES (?, ?)",
            (uid, now)
        )
        conn.commit()
        pid = cursor.lastrowid
        cursor.execute("SELECT * FROM patients WHERE id = ?", (pid,))
        patient = cursor.fetchone()
        print(f"[DB] New patient registered: UID={uid}")
    else:
        print(f"[DB] Returning patient: UID={uid}, Name={patient['name']}")

    conn.close()
    return dict(patient)


def update_patient(uid, name=None, age=None, gender=None, village=None):
    """Update patient demographic details."""
    conn = get_connection()
    cursor = conn.cursor()

    updates, params = [], []
    if name is not None:
        updates.append("name = ?");    params.append(name)
    if age is not None:
        updates.append("age = ?");     params.append(age)
    if gender is not None:
        updates.append("gender = ?");  params.append(gender)
    if village is not None:
        updates.append("village = ?"); params.append(village)

    if updates:
        params.append(uid)
        cursor.execute(
            f"UPDATE patients SET {', '.join(updates)} WHERE uid = ?",
            params
        )
        conn.commit()

    conn.close()


def get_all_patients():
    """Get all patients with their latest visit summary."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT p.*,
               v.heart_rate, v.temperature, v.spo2,
               v.mews_score, v.risk_level, v.trend_alert,
               v.created_at AS last_visit,
               (SELECT COUNT(*) FROM visits WHERE patient_id = p.id) AS visit_count
        FROM patients p
        LEFT JOIN visits v ON v.id = (
            SELECT id FROM visits
            WHERE patient_id = p.id
            ORDER BY created_at DESC LIMIT 1
        )
        ORDER BY v.created_at DESC
    ''')

    patients = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return patients


# ══════════════════════════════════════════════════════════
#  VISIT RECORDS
# ══════════════════════════════════════════════════════════

def record_visit(patient_id, vitals, triage_result):
    """Store a new visit with vitals and triage results."""
    conn = get_connection()
    cursor = conn.cursor()

    now = datetime.now().isoformat()
    cursor.execute('''
        INSERT INTO visits
        (patient_id, heart_rate, temperature, spo2,
         mews_score, risk_level,
         hr_trend, temp_trend, spo2_trend, trend_alert,
         device, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        patient_id,
        vitals['heart_rate'],
        vitals['temperature'],
        vitals['spo2'],
        triage_result['mews_score'],
        triage_result['risk_level'],
        triage_result.get('hr_trend'),
        triage_result.get('temp_trend'),
        triage_result.get('spo2_trend'),
        triage_result.get('trend_alert'),
        vitals.get('device', 'unknown'),
        now,
    ))

    visit_id = cursor.lastrowid

    # Queue for cloud sync
    cursor.execute(
        "INSERT INTO sync_log (visit_id, status) VALUES (?, 'pending')",
        (visit_id,)
    )

    conn.commit()
    conn.close()
    print(f"[DB] Visit #{visit_id} recorded for patient_id={patient_id}")
    return visit_id


def get_patient_history(patient_id, limit=10):
    """Get full visit history for a patient, newest first."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT * FROM visits
        WHERE patient_id = ?
        ORDER BY created_at DESC
        LIMIT ?
    ''', (patient_id, limit))

    visits = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return visits


def get_last_n_visits(patient_id, n=3):
    """Get last N visits for trend analysis (only vital fields)."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT heart_rate, temperature, spo2, created_at
        FROM visits
        WHERE patient_id = ?
        ORDER BY created_at DESC
        LIMIT ?
    ''', (patient_id, n))

    visits = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return visits


# ══════════════════════════════════════════════════════════
#  SYNC & STATISTICS
# ══════════════════════════════════════════════════════════

def get_pending_sync_count():
    """Count of visit records awaiting cloud sync."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM sync_log WHERE status = 'pending'")
    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_stats():
    """Dashboard aggregate statistics."""
    conn = get_connection()
    cursor = conn.cursor()

    stats = {}

    cursor.execute("SELECT COUNT(*) FROM patients")
    stats['total_patients'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM visits")
    stats['total_visits'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM visits WHERE risk_level = 'RED'")
    stats['critical_alerts'] = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM sync_log WHERE status = 'pending'")
    stats['pending_sync'] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT risk_level, COUNT(*) AS count
        FROM visits
        WHERE date(created_at) = date('now')
        GROUP BY risk_level
    """)
    stats['today_by_risk'] = {
        row['risk_level']: row['count'] for row in cursor.fetchall()
    }

    conn.close()
    return stats
