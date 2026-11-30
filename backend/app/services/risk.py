import math

WEIGHTS = {
    "fall_edge": 5, "excavation": 5,
    "no_helmet": 4, "vehicle_proximity": 4,
    "no_vest": 2, "no_boots": 2,
    "no_gloves": 1, "no_goggle": 1,
}
STATUS_FACTOR = {"confirmed": 1.0, "unverified": 0.5, "rejected": 0.0}


def inside_ratio(inner, outer):
    """Fraction of box `inner` lying inside box `outer`. Boxes are (x1, y1, x2, y2)."""
    w = max(0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    h = max(0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return (w * h) / area if area > 0 else 0.0


def risk_score(findings):
    """findings: [{"type": str, "confidence": 0..1, "status": str}]"""
    total, critical = 0.0, False
    for f in findings:
        status = f.get("status", "unverified")
        weight = WEIGHTS.get(f["type"], 0)
        # A human-confirmed finding counts fully, whatever the model's confidence.
        confidence = 1.0 if status == "confirmed" else f["confidence"]
        # Detector output is shown as-is; only free-text AI suggestions are discounted.
        factor = STATUS_FACTOR[status]
        if status == "unverified" and f.get("source") == "detector":
            factor = 1.0
        total += weight * confidence * factor
        if status == "confirmed" and weight >= 5:
            critical = True
    score = round(100 * (1 - math.exp(-total / 10)), 1)
    if critical or score >= 60:
        priority = "HIGH"
    elif score >= 30:
        priority = "MEDIUM"
    else:
        priority = "LOW"
    return {"score": score, "priority": priority}
