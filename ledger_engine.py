import hashlib
import json
import os
from datetime import datetime
from db_handler import get_connection
from web3 import Web3
from dotenv import load_dotenv
load_dotenv()
SEPOLIA_RPC_URL = os.getenv("SEPOLIA_RPC_URL")
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS")
PRIVATE_KEY = os.getenv("PRIVATE_KEY")
# Connect to Ethereum Sepolia
w3 = Web3(Web3.HTTPProvider(SEPOLIA_RPC_URL))
# Load ABI from HoneyChain.json in the root folder
with open("HoneyChain.json", "r") as f:
    contract_artifact = json.load(f)
    contract_abi = contract_artifact["abi"]
# Initialize the contract instance
contract = w3.eth.contract(
    address=Web3.to_checksum_address(CONTRACT_ADDRESS),
    abi=contract_abi
)
GENESIS_HASH = "0" * 64
def is_blockchain_connected():
    return w3.is_connected()
def _send_tx(tx_func):
    """Helper to sign, send, and wait for a Sepolia smart contract transaction."""
    if not PRIVATE_KEY:
        raise ValueError("PRIVATE_KEY is missing in .env")
    account = w3.eth.account.from_key(PRIVATE_KEY)
    nonce = w3.eth.get_transaction_count(account.address)
    tx = tx_func.build_transaction({
        "from": account.address,
        "nonce": nonce,
        "gasPrice": w3.eth.gas_price,
    })
    signed_tx = w3.eth.account.sign_transaction(tx, private_key=PRIVATE_KEY)
    tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    return receipt.transactionHash.hex()
# --- Smart Contract Wrappers ---
def register_batch_on_chain(batch_id, apiary_location, harvest_date, floral_source, net_weight_kg):
    return _send_tx(
        contract.functions.registerBatch(
            str(batch_id),
            str(apiary_location),
            str(harvest_date),
            str(floral_source),
            int(net_weight_kg),
        )
    )
def add_lab_report_on_chain(
    batch_id: str,
    ipfs_cid: str,
    moisture_pct: str,
    sugar_status: str,
    passed: bool,
):
    """Records FSSAI lab certification on Ethereum Sepolia."""
    fn = contract.functions.addLabReport(
        batch_id,
        ipfs_cid,
        moisture_pct,
        sugar_status,
        passed,
    )
    return _send_tx(fn)
def package_batch_on_chain(batch_id):
    return _send_tx(contract.functions.packageBatch(str(batch_id)))
def transfer_to_retail_on_chain(batch_id, retail_wallet):
    return _send_tx(
        contract.functions.transferToRetail(
            str(batch_id),
            Web3.to_checksum_address(retail_wallet),
        )
    )
def get_batch_on_chain(batch_id):
    return contract.functions.getBatch(str(batch_id)).call()
def get_lab_report_on_chain(batch_id):
    return contract.functions.getLabReport(str(batch_id)).call()
def get_transfer_history_on_chain(batch_id):
    return contract.functions.getTransferHistory(str(batch_id)).call()
# --- Local SQLite Hash-Chain Ledger ---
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