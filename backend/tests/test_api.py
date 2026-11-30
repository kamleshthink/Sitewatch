from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app import main
from app.db import get_session
from app.models import Finding, SitePhoto


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)

    def override_session():
        with Session(test_engine) as session:
            yield session

    main.app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(main, "engine", test_engine)
    monkeypatch.setattr(main, "UPLOAD_DIR", tmp_path / "uploads")
    test_client = TestClient(main.app)
    yield test_client
    test_client.close()
    main.app.dependency_overrides.clear()
    test_engine.dispose()


def jpeg_bytes(color=(20, 100, 180)):
    image = Image.new("RGB", (40, 30), color)
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def project_and_zone(client, name="East"):
    project = client.post("/api/projects", json={"name": "Tower", "location": "Site A"})
    assert project.status_code == 201
    zone = client.post(
        f"/api/projects/{project.json()['id']}/zones", json={"name": name}
    )
    assert zone.status_code == 201
    return project.json(), zone.json()


def upload(client, zone_id, content=None, filename="site.jpg", content_type="image/jpeg"):
    return client.post(
        f"/api/zones/{zone_id}/photos",
        files={"image": (filename, content if content is not None else jpeg_bytes(), content_type)},
    )


def test_health_and_project_zone_crud(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    project, zone = project_and_zone(client)
    assert client.get("/api/projects").json()[0]["id"] == project["id"]
    assert client.get(f"/api/projects/{project['id']}/zones").json()[0]["name"] == "East"
    assert client.get("/api/projects/999/zones").status_code == 404


def test_upload_reencodes_image_and_uses_random_name(client):
    _, zone = project_and_zone(client)
    first = upload(client, zone["id"], filename="../../same.jpg")
    second = upload(client, zone["id"], filename="../../same.jpg")
    assert first.status_code == second.status_code == 201
    assert first.json()["file_url"] != second.json()["file_url"]
    stored_files = list((Path(main.UPLOAD_DIR)).glob("*.jpg"))
    assert len(stored_files) == 2
    assert all(path.name != "same.jpg" and path.parent == Path(main.UPLOAD_DIR) for path in stored_files)
    with Image.open(stored_files[0]) as normalized:
        assert normalized.format == "JPEG"
        assert normalized.size == (40, 30)
    assert client.get(first.json()["file_url"]).status_code == 200


def test_upload_rejects_fake_image_unknown_zone_and_oversize(client, monkeypatch):
    assert upload(client, 999).status_code == 404
    _, zone = project_and_zone(client)
    assert upload(client, zone["id"], b"not an image").status_code == 415
    assert upload(client, zone["id"], b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
    monkeypatch.setattr(main, "MAX_IMAGE_PIXELS", 1)
    assert upload(client, zone["id"]).status_code == 413


def test_human_review_is_one_way_and_manual_finding_is_confirmed(client):
    _, zone = project_and_zone(client)
    photo = upload(client, zone["id"]).json()
    manual = client.post(
        f"/api/photos/{photo['id']}/findings",
        json={"type": "fall_edge", "evidence": "Unprotected slab edge"},
    )
    assert manual.status_code == 201
    assert manual.json()["source"] == "manual"
    assert manual.json()["status"] == "confirmed"
    assert client.patch(
        f"/api/findings/{manual.json()['id']}",
        json={"status": "rejected"},
    ).status_code == 409


def test_priorities_distinguish_not_assessed_and_latest_review_state(client):
    project, zone = project_and_zone(client)
    before = client.get(f"/api/projects/{project['id']}/priorities").json()
    assert before[0]["priority"] == "NOT ASSESSED"
    photo = upload(client, zone["id"]).json()
    with Session(main.engine) as session:
        stored = session.get(SitePhoto, photo["id"])
        stored.analysis_status = "done"
        session.add(stored)
        finding = Finding(
            photo_id=photo["id"], type="fall_edge", source="ai_suggestion",
            confidence=0.5, evidence="Open edge", status="unverified",
        )
        session.add(finding)
        session.commit()
        finding_id = finding.id
    reviewed = client.patch(
        f"/api/findings/{finding_id}",
        json={"status": "rejected", "note": "Guardrail confirmed on site"},
    )
    assert reviewed.status_code == 200
    priorities = client.get(f"/api/projects/{project['id']}/priorities").json()
    assert priorities[0]["priority"] == "LOW"
    assert priorities[0]["score"] == 0


def test_analysis_keeps_reviewed_and_manual_findings_on_rerun(client, tmp_path, monkeypatch):
    _, zone = project_and_zone(client)
    photo = upload(client, zone["id"]).json()
    weights = tmp_path / "ppe.pt"
    weights.write_bytes(b"mock weights")
    monkeypatch.setattr(main, "PPE_WEIGHTS", str(weights))
    monkeypatch.setattr(main, "AI_OBSERVATIONS_ENABLED", True)
    monkeypatch.setattr(main, "detect", lambda *args, **kwargs: [])
    monkeypatch.setattr(main, "observe", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline")))
    with Session(main.engine) as session:
        session.add_all([
            Finding(photo_id=photo["id"], type="no_helmet", source="manual",
                    confidence=1.0, status="confirmed", evidence="Engineer note"),
            Finding(photo_id=photo["id"], type="no_vest", source="detector",
                    confidence=0.9, status="confirmed"),
            Finding(photo_id=photo["id"], type="no_boots", source="detector",
                    confidence=0.8, status="unverified"),
        ])
        session.commit()
    response = client.post(f"/api/photos/{photo['id']}/analyze")
    assert response.status_code == 202
    result = client.get(f"/api/photos/{photo['id']}").json()
    assert result["analysis_status"] == "done"
    assert "AI observation failed: offline" in result["analysis_error"]
    assert {(f["source"], f["status"]) for f in result["findings"]} == {
        ("manual", "confirmed"), ("detector", "confirmed")
    }


def test_compare_rejects_photos_from_different_zones(client):
    project, zone = project_and_zone(client, "East")
    second_zone = client.post(
        f"/api/projects/{project['id']}/zones", json={"name": "West"}
    ).json()
    before = upload(client, zone["id"]).json()
    after = upload(client, second_zone["id"]).json()
    response = client.post("/api/changes", json={
        "before_photo_id": before["id"], "after_photo_id": after["id"],
    })
    assert response.status_code == 422


def test_photo_review_confirms_stage_and_report_separates_statuses(client):
    project, zone = project_and_zone(client)
    photo = upload(client, zone["id"]).json()
    confirmed = client.patch(
        f"/api/photos/{photo['id']}", json={"stage_confirmed": "masonry"}
    )
    assert confirmed.json()["stage_confirmed"] == "masonry"
    report = client.get(f"/api/projects/{project['id']}/zones/{zone['id']}/report")
    assert report.status_code == 200
    assert report.json()["disclaimer"] == "Decision support only. Not a safety certification."
