import os
import streamlit as st
from datetime import datetime
from io import BytesIO
import qrcode
from fpdf import FPDF
from db_handler import (
    init_db,
    get_connection,
    log_audit,
    record_bottling_lot,
)
from ledger_engine import (
    append_block,
    verify_chain,
    is_blockchain_connected,
    register_batch_on_chain,
    add_lab_report_on_chain,
    package_batch_on_chain,
    get_batch_on_chain,
)
from purity_rules import evaluate_fssai_purity, validate_bottling_operation

st.set_page_config(
    page_title="HoneyChain — Provenance & Purity Ledger",
    page_icon="logo.png",
    layout="wide",
)

# Display HoneyChain logo in top-left corner & sidebar
if os.path.exists("logo.png"):
    st.logo("logo.png", size="large")

init_db()


def get_default_base_url() -> str:
    """Reads PUBLIC_BASE_URL from environment variables or Streamlit secrets."""
    env_url = os.getenv("PUBLIC_BASE_URL")
    if env_url:
        return env_url.strip()
    try:
        if "PUBLIC_BASE_URL" in st.secrets:
            return str(st.secrets["PUBLIC_BASE_URL"]).strip()
    except Exception:
        pass
    return "http://localhost:8502"


DEFAULT_BASE_URL = get_default_base_url()


# ==============================================================================
# HELPER FUNCTIONS: QR CODE & PDF CERTIFICATE GENERATION (SPRINTS 2 & 3)
# ==============================================================================

def generate_qr_png(verify_url: str) -> bytes:
    """Generates a PNG QR code pointing to the public batch verification link."""
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(verify_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_quality_certificate_pdf(
    batch_row,
    lab_row,
    lot_rows,
    ledger_rows,
    chain_valid: bool,
    chain_msg: str,
) -> bytes:
    """Builds a downloadable FSSAI & Cryptographic Provenance Certificate PDF."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Header
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "HONEYCHAIN - PROVENANCE & QUALITY CERTIFICATE", ln=True, align="C")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, "SIH26021 | Tamper-Proof Honey Supply Chain Ledger (FSSAI Standard)", ln=True, align="C")
    pdf.ln(6)

    # Batch Provenance Details
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "1. Origin & Harvest Provenance", ln=True)
    pdf.set_font("Helvetica", "", 10)
    batch_id, beekeeper, region, floral, harvest_wt, rem_wt, state, created_at = batch_row
    pdf.cell(0, 6, f"Batch ID: {batch_id}", ln=True)
    pdf.cell(0, 6, f"Beekeeper Name: {beekeeper}", ln=True)
    pdf.cell(0, 6, f"Apiary Region: {region}", ln=True)
    pdf.cell(0, 6, f"Floral Source: {floral}", ln=True)
    pdf.cell(0, 6, f"Harvest Date: {created_at}", ln=True)
    pdf.cell(0, 6, f"Verified Net Harvest Weight: {harvest_wt} kg (Unbottled Remaining: {rem_wt} kg)", ln=True)
    pdf.cell(0, 6, f"Current Lifecycle Stage: {state}", ln=True)
    pdf.ln(5)

    # Lab Purity Results
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "2. FSSAI Laboratory Purity Analysis", ln=True)
    pdf.set_font("Helvetica", "", 10)
    if lab_row:
        _, _, inspector, moist, hmf, red_sug, sucrose, fssai_status, tested_at = lab_row
        pdf.cell(0, 6, f"Lab Inspector: {inspector} | Tested On: {tested_at}", ln=True)
        pdf.cell(0, 6, f"Moisture Content: {moist}% (FSSAI Limit: <= 20.0%)", ln=True)
        pdf.cell(0, 6, f"HMF Level: {hmf} mg/kg (FSSAI Limit: <= 80.0 mg/kg)", ln=True)
        pdf.cell(0, 6, f"Reducing Sugars: {red_sug}% (FSSAI Limit: >= 65.0%)", ln=True)
        pdf.cell(0, 6, f"Sucrose Content: {sucrose}% (FSSAI Limit: <= 5.0%)", ln=True)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 7, f"Certification Decision: {fssai_status}", ln=True)
    else:
        pdf.cell(0, 6, "No laboratory test recorded yet.", ln=True)
    pdf.ln(5)

    # Bottling & Mass-Balance Summary
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "3. Verified Packaging & Mass-Balance Lots", ln=True)
    pdf.set_font("Helvetica", "", 10)
    if lot_rows:
        for lot in lot_rows:
            lot_id, _, packed_wt, rem_after, op_type, mgr, packed_at = lot
            pdf.cell(
                0,
                6,
                f"- Lot {lot_id} ({op_type}): {packed_wt} kg packed by {mgr} on {packed_at} (Remaining: {rem_after} kg)",
                ln=True,
            )
    else:
        pdf.cell(0, 6, "No bottling lots packed yet.", ln=True)
    pdf.ln(5)

    # Cryptographic Hash Chain Verification
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "4. SHA-256 Cryptographic Ledger Proof", ln=True)
    pdf.set_font("Helvetica", "", 9)
    if ledger_rows:
        genesis_block = ledger_rows[0]
        latest_block = ledger_rows[-1]
        pdf.cell(0, 6, f"Genesis Block #{genesis_block[0]} Hash: {genesis_block[6]}", ln=True)
        pdf.cell(0, 6, f"Latest Block #{latest_block[0]} Hash:  {latest_block[6]}", ln=True)
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 11)
    status_label = "VERIFIED INTACT" if chain_valid else "ALERT: TAMPERING DETECTED"
    pdf.cell(0, 8, f"Ledger Integrity Status: {status_label} ({chain_msg})", ln=True)

    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(
        0,
        6,
        f"Generated by HoneyChain Ledger System on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        ln=True,
    )

    return bytes(pdf.output())


def render_public_verification_view(target_batch_id: str, base_url: str):
    """Renders the public no-login provenance timeline, QR label, and PDF certificate."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM batches WHERE batch_id = ?", (target_batch_id,))
    batch_row = cur.fetchone()

    if not batch_row:
        conn.close()
        st.error(f"Batch '{target_batch_id}' not found in the HoneyChain ledger.")
        return

    cur.execute(
        "SELECT * FROM lab_tests WHERE batch_id = ? ORDER BY test_id DESC LIMIT 1",
        (target_batch_id,),
    )
    lab_row = cur.fetchone()

    cur.execute(
        "SELECT * FROM bottling_lots WHERE parent_batch_id = ? ORDER BY packed_at ASC",
        (target_batch_id,),
    )
    lot_rows = cur.fetchall()

    cur.execute(
        "SELECT * FROM ledger_blocks WHERE batch_id = ? ORDER BY block_index ASC",
        (target_batch_id,),
    )
    ledger_rows = cur.fetchall()
    conn.close()

    # Run live SHA-256 verification across the entire chain
    chain_valid, chain_msg = verify_chain()

    if chain_valid:
        st.success(f"CRYPTOGRAPHIC PROOF VERIFIED: {chain_msg}")
    else:
        st.error(f"TAMPER ALERT: {chain_msg}")

    _, beekeeper, region, floral, harvest_wt, rem_wt, state, created_at = batch_row

    col_info, col_qr = st.columns([2, 1])

    with col_info:
        st.subheader(f"Batch Provenance Passport: {target_batch_id}")
        m1, m2, m3 = st.columns(3)
        m1.metric("Current Stage", state)
        m2.metric("Verified Harvest", f"{harvest_wt} kg")
        m3.metric("Remaining Unpacked", f"{rem_wt} kg")

        st.markdown(
            f"""
- **Beekeeper:** {beekeeper}
- **Apiary Region / District:** {region}
- **Floral Source:** {floral}
- **Harvest Timestamp:** {created_at}
            """
        )

        st.markdown("### FSSAI Laboratory Purity Parameters")
        if lab_row:
            _, _, inspector, moist, hmf, red_sug, sucrose, fssai_status, tested_at = lab_row
            if fssai_status == "APPROVED":
                st.success(f"FSSAI Status: APPROVED (Certified by {inspector} on {tested_at})")
            else:
                st.error(f"FSSAI Status: QUARANTINED (Flagged by {inspector} on {tested_at})")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Moisture (<=20%)", f"{moist}%")
            c2.metric("HMF (<=80)", f"{hmf} mg/kg")
            c3.metric("Red. Sugars (>=65%)", f"{red_sug}%")
            c4.metric("Sucrose (<=5%)", f"{sucrose}%")
        else:
            st.warning("Pending laboratory purity testing.")

    with col_qr:
        st.subheader("Consumer Scan QR")
        clean_base = base_url.rstrip("/")
        verify_link = f"{clean_base}/?verify_batch={target_batch_id}" if clean_base else f"?verify_batch={target_batch_id}"
        qr_bytes = generate_qr_png(verify_link)
        st.image(qr_bytes, caption=f"Scan to verify {target_batch_id}", width=210)
        st.caption(f"Link: `{verify_link}`")

        st.download_button(
            label="Download Jar QR Label (PNG)",
            data=qr_bytes,
            file_name=f"{target_batch_id}_QR.png",
            mime="image/png",
        )

        pdf_bytes = generate_quality_certificate_pdf(
            batch_row, lab_row, lot_rows, ledger_rows, chain_valid, chain_msg
        )
        st.download_button(
            label="Download Quality Certificate (PDF)",
            data=pdf_bytes,
            file_name=f"{target_batch_id}_Certificate.pdf",
            mime="application/pdf",
        )

    st.subheader("Verified Bottling & Mass-Balance Lots")
    if lot_rows:
        st.dataframe(
            [
                {
                    "Lot ID": r[0],
                    "Parent Batch": r[1],
                    "Packed Weight (kg)": r[2],
                    "Remaining After (kg)": r[3],
                    "Operation": r[4],
                    "Packaging Manager": r[5],
                    "Timestamp": r[6],
                }
                for r in lot_rows
            ],
            use_container_width=True,
        )
    else:
        st.info("No bottling lots recorded for this batch yet.")

    st.subheader("Batch Cryptographic Timeline (SHA-256 Blocks)")
    st.dataframe(
        [
            {
                "Block #": r[0],
                "Stage Event": r[2],
                "Actor Role": r[3],
                "Previous Hash": r[5][:20] + "...",
                "Current Hash": r[6][:20] + "...",
                "Timestamp": r[7],
            }
            for r in ledger_rows
        ],
        use_container_width=True,
    )


# ==============================================================================
# PUBLIC NO-LOGIN QR INTERCEPTOR (STEP 4)
# ==============================================================================

query_batch = st.query_params.get("verify_batch")
if query_batch:
    st.title("HoneyChain — Public Consumer Verification Portal")
    st.caption("No-Login Provenance & FSSAI Purity Verification (SIH26021)")
    if st.button("Exit Public Verification & Return to Role Portal"):
        st.query_params.clear()
        st.rerun()
    render_public_verification_view(query_batch.strip(), DEFAULT_BASE_URL)
    st.stop()


# ==============================================================================
# MAIN ROLE-BASED WORKFLOW PORTAL (STEPS 1–5 COMPLETE)
# ==============================================================================

st.title("HoneyChain — Tamper-Proof Honey Provenance & Purity Ledger")
st.caption("SIH26021 | Complete End-to-End Traceability: Harvest, FSSAI Lab, Mass-Balance Bottling, QR & Audit")

role = st.sidebar.selectbox(
    "Select Active Role (RBAC)",
    [
        "Beekeeper",
        "Quality Lab Inspector",
        "Packaging Manager",
        "Consumer Provenance Portal",
        "Ledger & Audit Verifier",
    ],
)

app_base_url = st.sidebar.text_input(
    "Deployment Base URL (for QR codes)",
    value=DEFAULT_BASE_URL,
    help="Paste your public Streamlit URL here so scanned QR codes open directly on mobile.",
)


# ------------------------------------------------------------------------------
# ROLE 1: BEEKEEPER
# ------------------------------------------------------------------------------
if role == "Beekeeper":
    st.header("1. Beekeeper — Register New Honey Harvest")

    with st.form("harvest_form"):
        batch_id = st.text_input("Batch ID (e.g., HC-2026-001)")
        beekeeper_name = st.text_input("Beekeeper Name")
        apiary_region = st.text_input("Apiary Region / District")
        floral_source = st.selectbox(
            "Floral Source",
            ["Wildflower", "Eucalyptus", "Mustard", "Litchi", "Multiflora"],
        )
        weight_kg = st.number_input(
            "Harvest Net Weight (kg)",
            min_value=1.0,
            max_value=5000.0,
            value=100.0,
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

                cur.execute(
                    """
                    INSERT INTO batches
                    (batch_id, beekeeper_name, apiary_region, floral_source,
                    harvest_weight_kg, remaining_weight_kg, current_state, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'HARVESTED', ?)
                    """,
                    (
                        batch_id,
                        beekeeper_name,
                        apiary_region,
                        floral_source,
                        weight_kg,
                        weight_kg,
                        now,
                    ),
                )
                conn.commit()

                payload = {
                    "beekeeper": beekeeper_name,
                    "region": apiary_region,
                    "floral_source": floral_source,
                    "weight_kg": weight_kg,
                }
                block_hash = append_block(batch_id, "HARVESTED", "Beekeeper", payload)
                log_audit("Beekeeper", "Registered Harvest", batch_id, "NONE -> HARVESTED")

                st.success(f"Batch {batch_id} recorded! SHA-256 Hash: {block_hash[:24]}...")

                if is_blockchain_connected():
                    try:
                        with st.spinner("Recording batch on Ethereum Sepolia..."):
                            tx_hash = register_batch_on_chain(
                                batch_id,
                                apiary_region,
                                now,
                                floral_source,
                                int(weight_kg),
                            )
                        st.success(
                            f"Recorded on Sepolia! [View Transaction on Etherscan](https://sepolia.etherscan.io/tx/{tx_hash})"
                        )
                    except Exception as chain_err:
                        st.warning(f"Saved locally, but Sepolia write failed: {chain_err}")
            except Exception as e:
                if conn:
                    conn.rollback()
                st.error(f"Error (Batch ID may already exist): {e}")
            finally:
                if conn:
                    conn.close()


# ------------------------------------------------------------------------------
# ROLE 2: QUALITY LAB INSPECTOR
# ------------------------------------------------------------------------------
elif role == "Quality Lab Inspector":
    st.header("2. Quality Lab Inspector — Automated FSSAI Purity Check")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT batch_id, beekeeper_name, floral_source, harvest_weight_kg
        FROM batches
        WHERE current_state = 'HARVESTED'
        """
    )
    pending_batches = cur.fetchall()
    conn.close()

    if not pending_batches:
        st.info("No batches currently awaiting laboratory testing (State: HARVESTED).")
    else:
        batch_options = {
            f"{b[0]} ({b[1]} - {b[2]}, {b[3]} kg)": b[0] for b in pending_batches
        }
        selected_label = st.selectbox("Select Harvested Batch to Test", list(batch_options.keys()))
        selected_batch = batch_options[selected_label]

        with st.form("lab_form"):
            inspector_name = st.text_input("Lab Inspector Name")
            moisture = st.number_input(
                "Moisture (%) [FSSAI Max: 20.0%]", min_value=0.0, max_value=100.0, value=18.2
            )
            hmf = st.number_input(
                "HMF (mg/kg) [FSSAI Max: 80.0]", min_value=0.0, max_value=500.0, value=24.5
            )
            reducing_sugars = st.number_input(
                "Reducing Sugars (%) [FSSAI Min: 65.0%]", min_value=0.0, max_value=100.0, value=71.0
            )
            sucrose = st.number_input(
                "Sucrose (%) [FSSAI Max: 5.0%]", min_value=0.0, max_value=100.0, value=2.8
            )
            test_submit = st.form_submit_button("Run FSSAI Rule Engine & Certify")

        if test_submit:
            inspector_name = inspector_name.strip()
            if not inspector_name:
                st.error("Enter Lab Inspector Name.")
            else:
                status, reasons = evaluate_fssai_purity(moisture, hmf, reducing_sugars, sucrose)
                new_state = "LAB_VERIFIED" if status == "APPROVED" else "QUARANTINED"

                conn = None
                try:
                    conn = get_connection()
                    cur = conn.cursor()
                    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                    cur.execute(
                        """
                        INSERT INTO lab_tests
                        (batch_id, inspector_name, moisture_pct, hmf_mg_kg,
                        reducing_sugars_pct, sucrose_pct, fssai_status, tested_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            selected_batch,
                            inspector_name,
                            moisture,
                            hmf,
                            reducing_sugars,
                            sucrose,
                            status,
                            now,
                        ),
                    )
                    cur.execute(
                        """
                        UPDATE batches
                        SET current_state = ?
                        WHERE batch_id = ? AND current_state = 'HARVESTED'
                        """,
                        (new_state, selected_batch),
                    )
                    if cur.rowcount != 1:
                        raise Exception("Batch is no longer awaiting laboratory testing.")

                    conn.commit()

                    payload = {
                        "inspector": inspector_name,
                        "moisture_pct": moisture,
                        "hmf_mg_kg": hmf,
                        "reducing_sugars_pct": reducing_sugars,
                        "sucrose_pct": sucrose,
                        "fssai_status": status,
                    }
                    append_block(selected_batch, new_state, "Quality Lab Inspector", payload)
                    log_audit(
                        "Quality Lab Inspector",
                        f"Lab Test ({status})",
                        selected_batch,
                        f"HARVESTED -> {new_state}",
                    )

                    if status == "APPROVED":
                        st.success(f"Batch {selected_batch} APPROVED! State moved to LAB_VERIFIED.")
                    else:
                        st.error(f"Batch {selected_batch} QUARANTINED! Blocked from bottling.")
                        for r in reasons:
                            st.write(f"- {r}")

                    if is_blockchain_connected():
                        try:
                            with st.spinner("Recording Lab report on Ethereum Sepolia..."):
                                tx_hash = add_lab_report_on_chain(
                                    selected_batch,
                                    "FSSAI_LAB_REPORT",
                                    f"{moisture}%",
                                    f"Red:{reducing_sugars}% Suc:{sucrose}%",
                                    status == "APPROVED",
                                )
                            st.success(
                                f"Lab Report recorded on Sepolia! [View Transaction on Etherscan](https://sepolia.etherscan.io/tx/{tx_hash})"
                            )
                        except Exception as chain_err:
                            st.warning(f"Saved locally, but Sepolia write failed: {chain_err}")
                except Exception as e:
                    if conn:
                        conn.rollback()
                    st.error(f"Laboratory testing error: {e}")
                finally:
                    if conn:
                        conn.close()


# ------------------------------------------------------------------------------
# ROLE 3: PACKAGING MANAGER (STEP 3 — MASS-BALANCE & QR GENERATION)
# ------------------------------------------------------------------------------
elif role == "Packaging Manager":
    st.header("3. Packaging Manager — Mass-Balance Bottling, Splitting & QR Generation")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT batch_id, beekeeper_name, floral_source, harvest_weight_kg, remaining_weight_kg, current_state
        FROM batches
        WHERE current_state IN ('LAB_VERIFIED', 'BOTTLED') AND remaining_weight_kg > 0
        """
    )
    eligible_batches = cur.fetchall()
    conn.close()

    if not eligible_batches:
        st.info("No LAB_VERIFIED batches with remaining unbottled weight available.")
    else:
        options = {
            f"{b[0]} | {b[2]} (Harvest: {b[3]} kg | Remaining: {b[4]} kg)": b
            for b in eligible_batches
        }
        chosen_label = st.selectbox("Select Approved Batch to Pack / Split", list(options.keys()))
        chosen_row = options[chosen_label]
        sel_batch_id, _, sel_floral, sel_harvest_wt, sel_rem_wt, sel_state = chosen_row

        col1, col2, col3 = st.columns(3)
        col1.metric("Total Harvest Weight", f"{sel_harvest_wt} kg")
        col2.metric("Already Bottled", f"{round(sel_harvest_wt - sel_rem_wt, 3)} kg")
        col3.metric("Available Remaining", f"{sel_rem_wt} kg")

        with st.form("bottling_form"):
            manager_name = st.text_input("Packaging Manager Name")
            lot_id = st.text_input("New Bottling Lot ID (e.g., LOT-001-A)")
            operation_type = st.selectbox(
                "Packaging Operation",
                ["Standard Bottling", "Lot Split", "Export Retail Pack"],
            )
            pack_weight = st.number_input(
                "Weight to Pack (kg)",
                min_value=0.1,
                max_value=5000.0,
                value=min(50.0, float(sel_rem_wt)),
            )
            pack_submit = st.form_submit_button("Verify Mass-Balance & Pack Lot")

        if pack_submit:
            manager_name = manager_name.strip()
            lot_id = lot_id.strip()

            if not manager_name or not lot_id:
                st.error("Please enter both Packaging Manager Name and Lot ID.")
            else:
                valid_guard, guard_msg = validate_bottling_operation(
                    sel_state, float(sel_rem_wt), float(pack_weight)
                )
                if not valid_guard:
                    st.error(guard_msg)
                else:
                    ok, msg, new_rem = record_bottling_lot(
                        lot_id=lot_id,
                        parent_batch_id=sel_batch_id,
                        packed_weight_kg=float(pack_weight),
                        operation_type=operation_type,
                        packaging_manager=manager_name,
                    )
                    if ok:
                        payload = {
                            "lot_id": lot_id,
                            "operation": operation_type,
                            "packed_weight_kg": float(pack_weight),
                            "remaining_weight_kg": new_rem,
                            "packaging_manager": manager_name,
                        }
                        block_hash = append_block(
                            sel_batch_id, "BOTTLED", "Packaging Manager", payload
                        )
                        log_audit(
                            "Packaging Manager",
                            f"Packed {pack_weight} kg ({lot_id})",
                            sel_batch_id,
                            f"{sel_state} -> BOTTLED (Rem: {new_rem} kg)",
                        )
                        st.success(f"{msg} | SHA-256 Block: {block_hash[:24]}...")

                        if is_blockchain_connected():
                            try:
                                with st.spinner("Updating package status on Ethereum Sepolia..."):
                                    tx_hash = package_batch_on_chain(sel_batch_id)
                                st.success(
                                    f"Packaged on Sepolia! [View Transaction on Etherscan](https://sepolia.etherscan.io/tx/{tx_hash})"
                                )
                            except Exception as chain_err:
                                st.warning(f"Saved locally, but Sepolia write failed: {chain_err}")

                        verify_url = f"{app_base_url.rstrip('/')}/?verify_batch={sel_batch_id}"
                        qr_png = generate_qr_png(verify_url)
                        st.image(qr_png, caption=f"Jar QR Code for {sel_batch_id}", width=200)
                        st.download_button(
                            "Download Jar QR Label (PNG)",
                            data=qr_png,
                            file_name=f"{sel_batch_id}_{lot_id}_QR.png",
                            mime="image/png",
                        )
                    else:
                        st.error(msg)

    # Show all bottling lots table below
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM bottling_lots ORDER BY packed_at DESC")
    all_lots = cur.fetchall()
    conn.close()

    if all_lots:
        st.subheader("All Packed Bottling Lots")
        st.dataframe(
            [
                {
                    "Lot ID": r[0],
                    "Parent Batch": r[1],
                    "Packed (kg)": r[2],
                    "Remaining (kg)": r[3],
                    "Operation": r[4],
                    "Manager": r[5],
                    "Packed At": r[6],
                }
                for r in all_lots
            ],
            use_container_width=True,
        )


# ------------------------------------------------------------------------------
# ROLE 4: CONSUMER PROVENANCE PORTAL (STEP 4 & 5 — QR & PDF CERTIFICATE)
# ------------------------------------------------------------------------------
elif role == "Consumer Provenance Portal":
    st.header("4. Consumer Provenance & Quality Certificate Portal")

    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT batch_id FROM batches ORDER BY created_at DESC")
    batch_ids = [r[0] for r in cur.fetchall()]
    conn.close()

    if not batch_ids:
        st.info("No batches recorded in the ledger yet.")
    else:
        selected_view_batch = st.selectbox("Select or Scan Batch ID to Inspect", batch_ids)
        render_public_verification_view(selected_view_batch, app_base_url)


# ------------------------------------------------------------------------------
# ROLE 5: LEDGER & AUDIT VERIFIER (STEP 5 — IMMUTABLE AUDIT LOG)
# ------------------------------------------------------------------------------
elif role == "Ledger & Audit Verifier":
    st.header("5. Cryptographic Hash-Chain & Immutable Audit Trail")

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

    st.subheader("Immutable Append-Only Audit Log")
    f_col1, f_col2 = st.columns(2)

    cur.execute("SELECT DISTINCT batch_id FROM audit_logs")
    audit_batches = ["All"] + [r[0] for r in cur.fetchall()]
    cur.execute("SELECT DISTINCT actor_role FROM audit_logs")
    audit_roles = ["All"] + [r[0] for r in cur.fetchall()]

    filter_batch = f_col1.selectbox("Filter Audit Log by Batch ID", audit_batches)
    filter_role = f_col2.selectbox("Filter Audit Log by Role", audit_roles)

    query = "SELECT log_id, timestamp, actor_role, action, batch_id, state_transition FROM audit_logs WHERE 1=1"
    params = []
    if filter_batch != "All":
        query += " AND batch_id = ?"
        params.append(filter_batch)
    if filter_role != "All":
        query += " AND actor_role = ?"
        params.append(filter_role)
    query += " ORDER BY log_id DESC"

    cur.execute(query, params)
    audit_rows = cur.fetchall()
    st.dataframe(
        [
            {
                "Log ID": r[0],
                "Timestamp": r[1],
                "Actor Role": r[2],
                "Action": r[3],
                "Batch ID": r[4],
                "State Transition": r[5],
            }
            for r in audit_rows
        ],
        use_container_width=True,
    )

    st.subheader("All Honey Batches (Live State & Mass Balance)")
    cur.execute("SELECT * FROM batches ORDER BY created_at DESC")
    batch_rows = cur.fetchall()
    st.dataframe(
        [
            {
                "Batch ID": r[0],
                "Beekeeper": r[1],
                "Region": r[2],
                "Floral Source": r[3],
                "Harvest (kg)": r[4],
                "Remaining (kg)": r[5],
                "State": r[6],
                "Created At": r[7],
            }
            for r in batch_rows
        ],
        use_container_width=True,
    )

    st.subheader("SHA-256 Cryptographic Ledger Blocks")
    cur.execute(
        """
        SELECT block_index, batch_id, stage_event, actor_role,
        previous_hash, current_hash, timestamp
        FROM ledger_blocks
        ORDER BY block_index ASC
        """
    )
    ledger_rows = cur.fetchall()
    st.dataframe(
        [
            {
                "Block #": r[0],
                "Batch ID": r[1],
                "Stage Event": r[2],
                "Actor": r[3],
                "Previous Hash": r[4],
                "Current Hash": r[5],
                "Timestamp": r[6],
            }
            for r in ledger_rows
        ],
        use_container_width=True,
    )

    conn.close()
