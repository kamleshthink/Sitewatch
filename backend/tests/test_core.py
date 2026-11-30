import cv2, numpy as np
from app.services.risk import risk_score, inside_ratio
from app.services.change import detect_changes

def scene(seed=1):
    r = np.random.default_rng(seed)
    img = np.full((720, 960, 3), 120, np.uint8)
    for _ in range(250):
        x, y = int(r.integers(0, 900)), int(r.integers(0, 660))
        c = tuple(int(v) for v in r.integers(0, 255, 3))
        cv2.rectangle(img, (x, y), (x + int(r.integers(10, 60)), y + int(r.integers(10, 60))), c, -1)
    return img

def test_risk_example():
    out = risk_score([
        {"type": "no_helmet", "confidence": 0.8, "source": "detector"},
        {"type": "no_vest", "confidence": 0.7, "source": "detector"}])
    assert out == {"score": 36.9, "priority": "MEDIUM"}, out

def test_empty_and_rejected():
    assert risk_score([])["score"] == 0
    assert risk_score([{"type": "fall_edge", "confidence": 1, "status": "rejected"}])["score"] == 0

def test_confirmed_critical_is_high():
    assert risk_score([{"type": "fall_edge", "confidence": 0.2, "status": "confirmed"}])["priority"] == "HIGH"

def test_inside_ratio():
    assert inside_ratio((0, 0, 10, 10), (0, 0, 20, 20)) == 1.0
    assert inside_ratio((0, 0, 10, 10), (5, 0, 20, 20)) == 0.5
    assert inside_ratio((0, 0, 10, 10), (30, 30, 40, 40)) == 0.0

def test_same_image_no_change():
    s = scene()
    out = detect_changes(s, s.copy())
    assert out["status"] == "ok" and out["regions"] == [], out

def test_new_object_detected_despite_small_shift():
    s = scene()
    t = s.copy()
    cv2.rectangle(t, (400, 300), (560, 440), (255, 255, 255), -1)
    t = cv2.warpAffine(t, np.float32([[1, 0, 6], [0, 1, 4]]), (960, 720))
    out = detect_changes(s, t)
    assert out["status"] == "ok" and len(out["regions"]) >= 1, out
    assert any(x < 480 < x + w and y < 370 < y + h for x, y, w, h in out["regions"]), out

def test_unrelated_images_rejected():
    out = detect_changes(scene(1), scene(99))
    assert out["status"] == "viewpoint_mismatch", out
