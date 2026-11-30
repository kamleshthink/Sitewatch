from types import SimpleNamespace

from app.services.detector import findings_from_detections
from app.services.gemini_observer import findings_from_observation, observe


def test_violation_linked_to_person():
    out = findings_from_detections([
        {"label": "Person", "confidence": 0.9, "box": [0, 0, 100, 300]},
        {"label": "no_helmet", "confidence": 0.8, "box": [30, 0, 70, 40]},
        {"label": "helmet", "confidence": 0.8, "box": [200, 0, 240, 40]},
        {"label": "no_vest", "confidence": 0.6, "box": [500, 0, 560, 90]},
    ])
    assert [f["type"] for f in out] == ["no_helmet", "no_vest"]
    assert [f["person_index"] for f in out] == [0, None]


def test_observer_parses_structured_reply():
    reply = ('{"stage":"masonry","visible_activities":["brickwork"],'
             '"possible_risks":[{"type":"fall_edge","evidence":"open slab edge"}],'
             '"image_quality_notes":"clear"}')
    fake = SimpleNamespace(interactions=SimpleNamespace(
        create=lambda **kw: SimpleNamespace(output_text=reply)))
    obs = observe(b"abc", client=fake)
    assert obs.stage == "masonry"
    assert findings_from_observation(obs)[0]["status"] == "unverified"
