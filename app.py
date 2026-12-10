
import streamlit as st
from datetime import datetime
from db_handler import init_db, get_connection, log_audit
from ledger_engine import append_block, verify_chain
from purity_rules import evaluate_fssai_purity

st.set_page_config(page_title="HoneyChain — Provenance & Purity Ledger", layout="wide")

init_db()

st.title("HoneyChain — Tamper-Proof Honey Provenance & Purity Ledger")
st.caption("SIH26021 | Phase 1 (50% Milestone): Harvest, Automated FSSAI Lab Check & SHA-256 Ledger")

role = st.sidebar.selectbox(
    "Select Active Role (RBAC)",
    ["Beekeeper", "Quality Lab Inspector", "Ledger & Audit Verifier"]
)

if role == "Beekeeper":
    st.header("1. Beekeeper — Register New Honey Harvest")

    with st.form("harvest_form"):
        batch_id = st.text_input("Batch ID (e.g., HC-2026-001)")
        beekeeper_name = st.text_input("Beekeeper Name")
        apiary_region = st.text_input("Apiary Region / District")
        floral_source = st.selectbox(
            "Floral Source",
            ["Wildflower", "Eucalyptus", "Mustard", "Litchi", "Multiflora"]
        )
        weight_kg = st.number_input(
            "Harvest Net Weight (kg)",
            min_value=1.0,
            max_value=5000.0,
            value=50.0
        )
        submitted = st.form_submit_button("Record Harvest Batch")

    if submitted:
        batch_id = batch_id.strip()
        beekeeper_name = beekeeper_name.strip()
        apiary_region = apiary_region.strip()

        if not batch_id or not beekeeper_name or not apiary_region:
            st.error("Please fill all required fields.")
        else:
            conn = None
            try:
                conn = get_connection()
                cur = conn.cursor()

                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                cur.execute("""
                    INSERT INTO batches
                    (batch_id, beekeeper_name, apiary_region, floral_source,
                    harvest_weight_kg, remaining_weight_kg, current_state, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'HARVESTED', ?)
                """, (
                    batch_id, beekeeper_name, apiary_region,
                    floral_source, weight_kg, weight_kg, now
                ))

                conn.commit()

                payload = {
                    "beekeeper": beekeeper_name,
                    "region": apiary_region,
                    "floral_source": floral_source,
                    "weight_kg": weight_kg
                }

                block_hash = append_block(
                    batch_id, "HARVESTED", "Beekeeper", payload
                )

                log_audit(
                    "Beekeeper",
                    "Registered Harvest",
                    batch_id,
                    "NONE -> HARVESTED"
                )

                st.success(
                    f"Batch {batch_id} recorded! SHA-256 Hash: {block_hash[:24]}..."
                )

            except Exception as e:
                if conn:
                    conn.rollback()
                st.error(f"Error (Batch ID may already exist): {e}")

            finally:
                if conn:
                    conn.close()


elif role == "Quality Lab Inspector":
    st.header("2. Quality Lab Inspector — Automated FSSAI Purity Check")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT batch_id, beekeeper_name, floral_source, harvest_weight_kg
        FROM batches
        WHERE current_state = 'HARVESTED'
    """)

    pending_batches = cur.fetchall()
    conn.close()

    if not pending_batches:
        st.info("No batches currently awaiting laboratory testing (State: HARVESTED).")

    else:
        batch_options = {
            f"{b[0]} ({b[1]} - {b[2]}, {b[3]} kg)": b[0]
            for b in pending_batches
        }

        selected_label = st.selectbox(
            "Select Harvested Batch to Test",
            list(batch_options.keys())
        )

        selected_batch = batch_options[selected_label]

        with st.form("lab_form"):
            inspector_name = st.text_input("Lab Inspector Name")

            moisture = st.number_input(
                "Moisture (%) [FSSAI Max: 20.0%]",
                min_value=0.0,
                max_value=100.0,
                value=18.2
            )

            hmf = st.number_input(
                "HMF (mg/kg) [FSSAI Max: 80.0]",
                min_value=0.0,
                max_value=500.0,
                value=32.0
            )

            reducing_sugars = st.number_input(
                "Reducing Sugars (%) [FSSAI Min: 65.0%]",
                min_value=0.0,
                max_value=100.0,
                value=70.5
            )

            sucrose = st.number_input(
                "Sucrose (%) [FSSAI Max: 5.0%]",
                min_value=0.0,
                max_value=100.0,
                value=2.8
            )

            test_submit = st.form_submit_button(
                "Run FSSAI Rule Engine & Certify"
            )

        if test_submit:
            inspector_name = inspector_name.strip()

            if not inspector_name:
                st.error("Enter Lab Inspector Name.")

            else:
                status, reasons = evaluate_fssai_purity(
                    moisture, hmf, reducing_sugars, sucrose
                )

                new_state = (
                    "LAB_VERIFIED" if status == "APPROVED" else "QUARANTINED"
                )

                conn = None

                try:
                    conn = get_connection()
                    cur = conn.cursor()

                    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    cur.execute("""
                        INSERT INTO lab_tests
                        (batch_id, inspector_name, moisture_pct, hmf_mg_kg,
                        reducing_sugars_pct, sucrose_pct, fssai_status, tested_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        selected_batch,
                        inspector_name,
                        moisture,
                        hmf,
                        reducing_sugars,
                        sucrose,
                        status,
                        now
                    ))

                    cur.execute("""
                        UPDATE batches
                        SET current_state = ?
                        WHERE batch_id = ? AND current_state = 'HARVESTED'
                    """, (new_state, selected_batch))

                    if cur.rowcount != 1:
                        raise Exception("Batch is no longer awaiting laboratory testing.")

                    conn.commit()

                    payload = {
                        "inspector": inspector_name,
                        "moisture_pct": moisture,
                        "hmf_mg_kg": hmf,
                        "reducing_sugars_pct": reducing_sugars,
                        "sucrose_pct": sucrose,
                        "fssai_status": status
                    }

                    append_block(
                        selected_batch,
                        new_state,
                        "Quality Lab Inspector",
                        payload
                    )

                    log_audit(
                        "Quality Lab Inspector",
                        f"Lab Test ({status})",
                        selected_batch,
                        f"HARVESTED -> {new_state}"
                    )

                    if status == "APPROVED":
                        st.success(
                            f"Batch {selected_batch} APPROVED! State moved to LAB_VERIFIED."
                        )

                    else:
                        st.error(
                            f"Batch {selected_batch} QUARANTINED! Blocked from bottling."
                        )

                        for r in reasons:
                            st.write(f"- {r}")

                except Exception as e:
                    if conn:
                        conn.rollback()

                    st.error(f"Laboratory testing error: {e}")

                finally:
                    if conn:
                        conn.close()


elif role == "Ledger & Audit Verifier":
    st.header("3. Cryptographic Hash-Chain & Audit Trail")

    if st.button("Verify Ledger Integrity Now"):
        try:
            is_valid, message = verify_chain()

            if is_valid:
                st.success(f"INTEGRITY VALID: {message}")

            else:
                st.error(f"TAMPERING DETECTED: {message}")

        except Exception as e:
            st.error(f"Ledger verification error: {e}")

    conn = get_connection()
    cur = conn.cursor()

    st.subheader("All Honey Batches")

    cur.execute("SELECT * FROM batches")
    st.dataframe(cur.fetchall(), width="stretch")

    st.subheader("SHA-256 Ledger Blocks")

    cur.execute("""
        SELECT block_index, batch_id, stage_event, actor_role,
        previous_hash, current_hash, timestamp
        FROM ledger_blocks
    """)

    st.dataframe(cur.fetchall(), width="stretch")

    conn.close()
