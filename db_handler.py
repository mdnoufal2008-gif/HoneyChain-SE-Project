import sqlite3
from datetime import datetime
DB_NAME = "honeychain.db"
def get_connection():
    """Returns a SQLite connection to honeychain.db."""
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    return conn
def init_db():
    """Initializes existing Sprint 1-2 tables and adds Sprint 2-3 bottling & audit tables."""
    conn = get_connection()
    cur = conn.cursor()
    # 1. Existing Batches Table (Preserved 100%)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS batches (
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
    # 2. Existing Lab Tests Table (Preserved 100%)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS lab_tests (
            test_id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id TEXT NOT NULL,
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

    # 3. Existing SHA-256 Ledger Blocks Table (Preserved 100%)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ledger_blocks (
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

    # 4. NEW: Bottling & Mass-Balance Lots Table (Sprint 2 Completion)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS bottling_lots (
            lot_id TEXT PRIMARY KEY,
            parent_batch_id TEXT NOT NULL,
            packed_weight_kg REAL NOT NULL,
            remaining_after_kg REAL NOT NULL,
            operation_type TEXT NOT NULL,
            packaging_manager TEXT NOT NULL,
            packed_at TEXT NOT NULL,
            FOREIGN KEY (parent_batch_id) REFERENCES batches(batch_id)
        )
    """)

    # 5. NEW: Append-Only Audit Logs Table (Sprint 3)
    # RULE: Never write UPDATE or DELETE queries for audit_logs.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            batch_id TEXT NOT NULL,
            state_transition TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()
def log_audit(actor_role: str, action: str, batch_id: str, state_transition: str):
    """Preserves your existing 4-argument signature and writes an immutable audit row."""
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("""
        INSERT INTO audit_logs (timestamp, actor_role, action, batch_id, state_transition)
        VALUES (?, ?, ?, ?, ?)
    """, (now, actor_role, action, batch_id, state_transition))
    conn.commit()
    conn.close()
def get_batch_remaining_weight(batch_id: str) -> float:
    """Returns current unbottled weight (kg) for a batch."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT remaining_weight_kg FROM batches WHERE batch_id = ?", (batch_id,))
    row = cur.fetchone()
    conn.close()
    return float(row[0]) if row else 0.0


def record_bottling_lot(
    lot_id: str,
    parent_batch_id: str,
    packed_weight_kg: float,
    operation_type: str,
    packaging_manager: str,
):
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT remaining_weight_kg, current_state FROM batches WHERE batch_id = ?",
            (parent_batch_id,),
        )
        row = cur.fetchone()
        if not row:
            return False, f"Batch '{parent_batch_id}' does not exist.", 0.0
        remaining_kg, current_state = float(row[0]), row[1]
        if current_state not in ("LAB_VERIFIED", "BOTTLED"):
            return (
                False,
                f"Stage violation: Batch is in '{current_state}' state. Only LAB_VERIFIED batches can be bottled.",
                remaining_kg,
            )
        packed_kg = float(packed_weight_kg)
        if packed_kg <= 0:
            return False, "Packed weight must be greater than 0 kg.", remaining_kg
        if packed_kg > remaining_kg:
            return (
                False,
                f"Mass-balance violation: Requested {packed_kg} kg exceeds remaining {remaining_kg} kg!",
                remaining_kg,
            )

        new_remaining = round(remaining_kg - packed_kg, 3)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cur.execute("""
            INSERT INTO bottling_lots
            (lot_id, parent_batch_id, packed_weight_kg, remaining_after_kg, operation_type, packaging_manager, packed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (lot_id, parent_batch_id, packed_kg, new_remaining, operation_type, packaging_manager, now))

        cur.execute("""
            UPDATE batches
            SET remaining_weight_kg = ?, current_state = 'BOTTLED'
            WHERE batch_id = ?
        """, (new_remaining, parent_batch_id))
        conn.commit()
        return True, f"Lot '{lot_id}' ({packed_kg} kg) packed! Remaining weight: {new_remaining} kg.", new_remaining
    except sqlite3.IntegrityError:
        conn.rollback()
        return False, f"Lot ID '{lot_id}' already exists. Choose a unique Lot ID.", 0.0
    except Exception as e:
        conn.rollback()
        return False, f"Database error: {e}", 0.0
    finally:
        conn.close()
if __name__ == "__main__":
    init_db()
    print("db_handler.py verified: all 5 tables ready.")