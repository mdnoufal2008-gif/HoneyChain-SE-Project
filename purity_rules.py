def evaluate_fssai_purity(moisture_pct: float, hmf_mg_kg: float, reducing_sugars_pct: float, sucrose_pct: float):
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
