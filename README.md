# HoneyChain — Tamper-Proof Honey Provenance & Purity Ledger (100% Release)

**Course:** BACSE204 - Software Engineering  
**Student:** S. Mohamed Noufal (25BCE5810)  
**Problem Statement:** SIH26021 — End-to-End Honey Traceability, Automated FSSAI Quality Compliance, Mass-Balance Bottling & Cryptographic Provenance Verification.

## Overview
HoneyChain eliminates honey adulteration, bulk dilution, and unverified origin claims by enforcing strict stage-gate transitions, automated FSSAI laboratory testing, mass-balance weight conservation during bottling/splitting, and a SHA-256 tamper-evident hash chain.

## Complete 100% Feature Set
1. **Role-Based Access Control (5 Active Roles):**
   - **Beekeeper:** Registers new raw honey harvests (`HARVESTED` state) with apiary region, floral source, and verified net weight (kg).
   - **Quality Lab Inspector:** Evaluates moisture ($\le 20.0\%$), HMF ($\le 80.0\text{ mg/kg}$), reducing sugars ($\ge 65.0\%$), and sucrose ($\le 5.0\%$) against FSSAI standards. Automatically approves (`LAB_VERIFIED`) or blocks (`QUARANTINED`) adulterated batches.
   - **Packaging Manager:** Enforces mass-balance weight conservation (`packed_weight_kg <= remaining_weight_kg`) across lot splits and generates printable jar QR codes.
   - **Consumer Provenance Portal (Public No-Login Scan):** Supports direct URL query scanning (`/?verify_batch=<BATCH_ID>`), full lifecycle timeline inspection, PNG QR label download, and 1-click **PDF Quality & Provenance Certificate** download.
   - **Ledger & Audit Verifier:** Runs live full-chain SHA-256 hash verification to detect any database tampering and displays a filterable, append-only immutable audit trail.

## Tech Stack
- **Frontend & Public Portal:** Streamlit
- **Database:** SQLite (`honeychain.db` — 5 normalized tables: `batches`, `lab_tests`, `ledger_blocks`, `bottling_lots`, `audit_logs`)
- **Cryptography:** Python `hashlib` (SHA-256 linked hash chain)
- **QR & PDF Reporting:** `qrcode[pil]`, `fpdf2`

## How to Run Locally or in Codespaces
```bash
pip install -r requirements.txt
python db_handler.py
streamlit run app.py