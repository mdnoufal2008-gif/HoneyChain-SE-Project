import sqlite3
from datetime import datetime
DB_NAME = "honeychain.db"
def get_connection():
    return sqlite3.connect(DB_NAME, check_same_thread=False)
def init_db():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS batches (
            batch_id TEXT PRIMARY KEY,
            beekeeper_name TEXT NOT NULL,
            apiary_region TEXT NOT NULL,
            floral_source TEXT NOT NULL,
            harvest_weight_kg REAL NOT NULL,
            remaining_weight_kg REAL NOT NULL,
            current_state TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""CREATE TABLE IF NOT EXISTS lab_tests (
            test_id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT UNIQUE NOT NULL,
            inspector_name TEXT NOT NULL,
            moisture_pct REAL NOT NULL,
            hmf_mg_kg REAL NOT NULL,
            reducing_sugars_pct REAL NOT NULL,
            sucrose_pct REAL NOT NULL,
            fssai_status TEXT NOT NULL,
            tested_at TEXT NOT NULL,
            FOREIGN KEY (batch_id) REFERENCES batches(batch_id)
        )
    """)
    cur.execute("""CREATE TABLE IF NOT EXISTS ledger_blocks (
            block_index INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
            stage_event TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            current_hash TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            batch_id TEXT NOT NULL,
            state_transition TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()
def log_audit(actor_role, action, batch_id, state_transition):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO audit_logs (actor_role, action, batch_id, state_transition, timestamp) VALUES (?, ?, ?, ?, ?)",
        (actor_role, action, batch_id, state_transition, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    )
    conn.commit()
    conn.close()
