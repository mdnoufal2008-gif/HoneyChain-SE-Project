import hashlib
import json
from datetime import datetime
from db_handler import get_connection
GENESIS_HASH = "0" * 64
def compute_sha256(batch_id, stage_event, actor_role, payload_dict, previous_hash, timestamp):
    raw = json.dumps({
        "batch_id": batch_id,
        "stage_event": stage_event,
        "actor_role": actor_role,
        "payload": payload_dict,
        "previous_hash": previous_hash,
        "timestamp": timestamp
    }, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
def append_block(batch_id, stage_event, actor_role, payload_dict):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT current_hash FROM ledger_blocks ORDER BY block_index DESC LIMIT 1")
    row = cur.fetchone()
    previous_hash = row[0] if row else GENESIS_HASH
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    current_hash = compute_sha256(batch_id, stage_event, actor_role, payload_dict, previous_hash, timestamp)
    payload_json = json.dumps(payload_dict, sort_keys=True)
    cur.execute("""
        INSERT INTO ledger_blocks (batch_id, stage_event, actor_role, payload_json, previous_hash, current_hash, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (batch_id, stage_event, actor_role, payload_json, previous_hash, current_hash, timestamp))
    conn.commit()
    conn.close()
    return current_hash
def verify_chain():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT block_index, batch_id, stage_event, actor_role, payload_json, previous_hash, current_hash, timestamp FROM ledger_blocks ORDER BY block_index ASC")
    rows = cur.fetchall()
    conn.close()
    expected_prev_hash = GENESIS_HASH
    for row in rows:
        block_index, batch_id, stage_event, actor_role, payload_json, prev_hash, curr_hash, timestamp = row
        if prev_hash != expected_prev_hash:
            return False, f"Broken chain link at Block #{block_index} (Batch {batch_id})"
        recomputed_hash = compute_sha256(
            batch_id, stage_event, actor_role, json.loads(payload_json), prev_hash, timestamp
        )
        if recomputed_hash != curr_hash:
            return False, f"Data tampered inside Block #{block_index} (Batch {batch_id})!"
        expected_prev_hash = curr_hash
    return True, f"All {len(rows)} ledger blocks verified intact."
