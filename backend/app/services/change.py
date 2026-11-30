import cv2
import numpy as np


def _prep(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)
    return cv2.GaussianBlur(g, (7, 7), 0)


def detect_changes(before, after, min_inliers=25, diff_thresh=40, min_area_frac=0.005):
    """Compare two BGR photos taken from (nearly) the same viewpoint."""
    a, b = _prep(before), _prep(after)
    orb = cv2.ORB_create(4000)
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    if da is None or db is None:
        return {"status": "viewpoint_mismatch", "regions": []}
    matches = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(db, da)
    if len(matches) < min_inliers:
        return {"status": "viewpoint_mismatch", "regions": []}
    src = np.float32([kb[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
    dst = np.float32([ka[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if H is None or int(mask.sum()) < min_inliers:
        return {"status": "viewpoint_mismatch", "regions": []}
    h, w = a.shape
    warped = cv2.warpPerspective(b, H, (w, h))
    valid = cv2.warpPerspective(np.full(b.shape, 255, np.uint8), H, (w, h))
    valid = cv2.erode(valid, np.ones((15, 15), np.uint8))
    diff = cv2.absdiff(a, warped)
    _, th = cv2.threshold(diff, diff_thresh, 255, cv2.THRESH_BINARY)
    th = cv2.bitwise_and(th, valid)
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions = [list(cv2.boundingRect(c)) for c in contours
               if cv2.contourArea(c) >= min_area_frac * w * h]
    changed = float(np.count_nonzero(th)) / max(1, np.count_nonzero(valid))
    return {"status": "ok", "changed_fraction": round(changed, 4), "regions": regions}
