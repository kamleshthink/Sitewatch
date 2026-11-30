"""PPE detection with a trained Ultralytics YOLO model."""
from functools import lru_cache

from .risk import inside_ratio

VIOLATIONS = {"no_helmet", "no_vest", "no_boots", "no_gloves", "no_goggle"}


@lru_cache(maxsize=2)
def load_model(weights: str):
    from ultralytics import YOLO  # imported lazily so tests run without it
    return YOLO(weights)


def detect(image, weights: str, conf: float = 0.35) -> list[dict]:
    """image: file path or BGR numpy array. Returns every detected box."""
    result = load_model(weights).predict(image, conf=conf, verbose=False)[0]
    return [
        {"label": result.names[int(b.cls)], "confidence": round(float(b.conf), 3),
         "box": [round(float(v), 1) for v in b.xyxy[0]]}
        for b in result.boxes
    ]


def findings_from_detections(detections: list[dict]) -> list[dict]:
    """Keep only violations and link each to the person box that best contains it."""
    people = [d["box"] for d in detections if d["label"] == "Person"]
    findings = []
    for d in detections:
        if d["label"] not in VIOLATIONS:
            continue
        ratios = [inside_ratio(d["box"], p) for p in people]
        best = max(range(len(ratios)), key=ratios.__getitem__) if ratios else None
        findings.append({
            "type": d["label"], "confidence": d["confidence"], "box": d["box"],
            "source": "detector", "status": "unverified",
            "person_index": best if best is not None and ratios[best] >= 0.5 else None,
        })
    return findings
