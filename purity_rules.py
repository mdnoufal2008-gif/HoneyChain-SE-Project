from typing import Tuple, List
def evaluate_fssai_purity(
    moisture_pct: float,
    hmf_mg_kg: float,
    reducing_sugars_pct: float,
    sucrose_pct: float,
) -> Tuple[str, List[str]]:
    """
    Evaluates raw laboratory measurements against FSSAI honey purity standards.
    Returns ('APPROVED' | 'QUARANTINED', list_of_reasons).
    """
    reasons = []
    if moisture_pct > 20.0:
        reasons.append(f"Moisture {moisture_pct}% exceeds max limit (20.0%)")
    if hmf_mg_kg > 80.0:
        reasons.append(f"HMF {hmf_mg_kg} mg/kg exceeds max limit (80.0 mg/kg)")
    if reducing_sugars_pct < 65.0:
        reasons.append(f"Reducing Sugars {reducing_sugars_pct}% below min limit (65.0%)")
    if sucrose_pct > 5.0:
        reasons.append(f"Sucrose {sucrose_pct}% exceeds max limit (5.0%)")
    if len(reasons) == 0:
        return "APPROVED", ["All FSSAI honey purity standards satisfied."]
    return "QUARANTINED", reasons
def validate_bottling_operation(
    current_state: str,
    remaining_weight_kg: float,
    requested_weight_kg: float,
) -> Tuple[bool, str]:
    """
    Enforces strict stage progression and mass-balance conservation before bottling/splitting.
    Prevents bottling unverified/quarantined batches or packing more weight than verified.
    """
    if current_state not in ("LAB_VERIFIED", "BOTTLED"):
        return (
            False,
            f"Stage Guard Blocked: Batch is currently '{current_state}'. Only 'LAB_VERIFIED' batches can be bottled.",
        )
    if remaining_weight_kg <= 0:
        return False, "Mass-Balance Blocked: 0.0 kg remaining in this batch."
    if requested_weight_kg <= 0:
        return False, "Invalid Weight: Packed weight must be greater than 0.0 kg."
    if requested_weight_kg > remaining_weight_kg:
        return (
            False,
            f"Dilution / Over-Pack Blocked: Requested {requested_weight_kg} kg exceeds available {remaining_weight_kg} kg.",
        )
    return True, "Mass-balance and stage rules satisfied."