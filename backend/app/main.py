import json
import uuid
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Optional

import cv2
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlmodel import Session, select

from . import models
from .config import (
    AI_OBSERVATIONS_ENABLED, MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS,
    MAX_UPLOAD_BYTES, PPE_WEIGHTS, UPLOAD_DIR,
)
from .db import create_db_and_tables, engine, get_session
from .models import ChangeResult, Finding, Project, SitePhoto, Zone
from .schemas import (
    ChangeRequest, FindingReview, ManualFindingCreate, PhotoReview,
    ProjectCreate, ZoneCreate,
)
from .services.change import detect_changes
from .services.detector import detect, findings_from_detections
from .services.gemini_observer import findings_from_observation, observe
from .services.risk import risk_score

@asynccontextmanager
async def lifespan(_: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    create_db_and_tables()
    yield


app = FastAPI(
    title="Construction Progress & Safety Monitor",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _project_or_404(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _zone_or_404(session: Session, zone_id: int) -> Zone:
    zone = session.get(Zone, zone_id)
    if zone is None:
        raise HTTPException(status_code=404, detail="Zone not found")
    return zone


def _photo_or_404(session: Session, photo_id: int) -> SitePhoto:
    photo = session.get(SitePhoto, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photo not found")
    return photo


def _finding_payload(finding: Finding) -> dict:
    return {
        "id": finding.id, "photo_id": finding.photo_id, "type": finding.type,
        "source": finding.source, "confidence": finding.confidence,
        "box": json.loads(finding.box_json) if finding.box_json else None,
        "evidence": finding.evidence, "status": finding.status,
        "person_index": finding.person_index, "reviewed_at": finding.reviewed_at,
        "note": finding.note,
    }


def _photo_payload(session: Session, photo: SitePhoto) -> dict:
    findings = session.exec(select(Finding).where(Finding.photo_id == photo.id)).all()
    return {
        "id": photo.id, "zone_id": photo.zone_id, "taken_at": photo.taken_at,
        "stage_suggested": photo.stage_suggested,
        "stage_confirmed": photo.stage_confirmed,
        "analysis_status": photo.analysis_status,
        "analysis_error": photo.analysis_error,
        "file_url": f"/api/photos/{photo.id}/file",
        "findings": [_finding_payload(f) for f in findings],
    }


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/api/projects", status_code=201)
def create_project(payload: ProjectCreate, session: Session = Depends(get_session)):
    project = Project(name=payload.name.strip(), location=payload.location.strip())
    if not project.name:
        raise HTTPException(status_code=422, detail="Project name is required")
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@app.get("/api/projects")
def list_projects(session: Session = Depends(get_session)):
    return session.exec(select(Project).order_by(Project.created_at.desc())).all()


@app.post("/api/projects/{project_id}/zones", status_code=201)
def create_zone(project_id: int, payload: ZoneCreate, session: Session = Depends(get_session)):
    _project_or_404(session, project_id)
    zone = Zone(project_id=project_id, name=payload.name.strip())
    if not zone.name:
        raise HTTPException(status_code=422, detail="Zone name is required")
    session.add(zone)
    session.commit()
    session.refresh(zone)
    return zone


@app.get("/api/projects/{project_id}/zones")
def list_zones(project_id: int, session: Session = Depends(get_session)):
    _project_or_404(session, project_id)
    return session.exec(select(Zone).where(Zone.project_id == project_id)).all()


@app.post("/api/zones/{zone_id}/photos", status_code=201)
async def upload_photo(
    zone_id: int,
    image: UploadFile = File(...),
    taken_at: Optional[datetime] = Form(default=None),
    session: Session = Depends(get_session),
):
    _zone_or_404(session, zone_id)
    contents = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Photo exceeds the 10 MB limit")
    try:
        with Image.open(BytesIO(contents)) as source:
            if source.format not in {"JPEG", "PNG"}:
                raise HTTPException(status_code=415, detail="Only JPEG and PNG photos are accepted")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Photo dimensions exceed the supported pixel limit")
            source.verify()
        with Image.open(BytesIO(contents)) as source:
            normalized = ImageOps.exif_transpose(source).convert("RGB")
            normalized.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION))
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid JPEG or PNG") from exc

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    target = UPLOAD_DIR / filename
    normalized.save(target, format="JPEG", quality=90, optimize=True)
    photo = SitePhoto(
        zone_id=zone_id, file_path=str(target),
        taken_at=taken_at or datetime.now(timezone.utc),
    )
    session.add(photo)
    session.commit()
    session.refresh(photo)
    return _photo_payload(session, photo)


@app.get("/api/zones/{zone_id}/photos")
def list_photos(zone_id: int, session: Session = Depends(get_session)):
    _zone_or_404(session, zone_id)
    photos = session.exec(
        select(SitePhoto).where(SitePhoto.zone_id == zone_id)
        .order_by(SitePhoto.taken_at.desc())
    ).all()
    return [_photo_payload(session, photo) for photo in photos]


@app.get("/api/photos/{photo_id}")
def get_photo(photo_id: int, session: Session = Depends(get_session)):
    return _photo_payload(session, _photo_or_404(session, photo_id))


@app.get("/api/photos/{photo_id}/file")
def photo_file(photo_id: int, session: Session = Depends(get_session)):
    photo = _photo_or_404(session, photo_id)
    image_path = Path(photo.file_path).resolve()
    if not image_path.is_relative_to(UPLOAD_DIR.resolve()) or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Photo file not found")
    return FileResponse(image_path, media_type="image/jpeg")


def _analyze_photo(photo_id: int) -> None:
    detections_findings: list[dict] = []
    observations_findings: list[dict] = []
    stage: Optional[str] = None
    errors = []
    with Session(engine) as session:
        photo = session.get(SitePhoto, photo_id)
        if photo is None:
            return
        photo.analysis_status = "running"
        photo.analysis_error = None
        session.add(photo)
        session.commit()
        image_path = photo.file_path

    if Path(PPE_WEIGHTS).is_file():
        try:
            detections_findings = findings_from_detections(detect(image_path, PPE_WEIGHTS))
        except Exception as exc:
            errors.append(f"PPE detector failed: {exc}")
    else:
        errors.append(f"PPE weights not found: {PPE_WEIGHTS}")

    if AI_OBSERVATIONS_ENABLED:
        try:
            with open(image_path, "rb") as photo_file:
                observation = observe(photo_file.read(), mime_type="image/jpeg")
            stage = observation.stage
            observations_findings = findings_from_observation(observation)
        except Exception as exc:
            errors.append(f"AI observation failed: {exc}")
    else:
        errors.append("AI observations are disabled (AI_OBSERVATIONS_ENABLED=false)")

    with Session(engine) as session:
        photo = session.get(SitePhoto, photo_id)
        if photo is None:
            return
        outputs = detections_findings + observations_findings
        succeeded = Path(PPE_WEIGHTS).is_file() and not any(
            error.startswith("PPE detector failed:") for error in errors
        )
        succeeded = succeeded or stage is not None
        if succeeded:
            old = session.exec(
                select(Finding).where(
                    Finding.photo_id == photo_id,
                    Finding.status == "unverified",
                    Finding.source.in_(["detector", "ai_suggestion"]),
                )
            ).all()
            for finding in old:
                session.delete(finding)
            for item in outputs:
                session.add(Finding(
                    photo_id=photo_id, type=item["type"], source=item["source"],
                    confidence=item["confidence"],
                    box_json=json.dumps(item["box"]) if item.get("box") else None,
                    evidence=item.get("evidence"),
                    person_index=item.get("person_index"),
                    status="unverified",
                ))
            if stage is not None:
                photo.stage_suggested = stage
            photo.analysis_status = "done"
            photo.analysis_error = "; ".join(errors) or None
        else:
            photo.analysis_status = "failed"
            photo.analysis_error = "; ".join(errors)
        session.add(photo)
        session.commit()


@app.post("/api/photos/{photo_id}/analyze", status_code=202)
def analyze_photo(
    photo_id: int,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
):
    photo = _photo_or_404(session, photo_id)
    photo.analysis_status = "pending"
    photo.analysis_error = None
    session.add(photo)
    session.commit()
    background_tasks.add_task(_analyze_photo, photo_id)
    return {"photo_id": photo_id, "analysis_status": "pending"}


@app.patch("/api/findings/{finding_id}")
def review_finding(
    finding_id: int,
    payload: FindingReview,
    session: Session = Depends(get_session),
):
    finding = session.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found")
    if finding.status != "unverified":
        raise HTTPException(status_code=409, detail="Reviewed findings cannot be changed")
    finding.status = payload.status
    finding.note = payload.note
    finding.reviewed_at = datetime.now(timezone.utc)
    session.add(finding)
    session.commit()
    session.refresh(finding)
    return _finding_payload(finding)


@app.post("/api/photos/{photo_id}/findings", status_code=201)
def create_manual_finding(
    photo_id: int,
    payload: ManualFindingCreate,
    session: Session = Depends(get_session),
):
    _photo_or_404(session, photo_id)
    finding = Finding(
        photo_id=photo_id, type=payload.type, source="manual",
        confidence=1.0, evidence=payload.evidence.strip(),
        status="confirmed", reviewed_at=datetime.now(timezone.utc),
    )
    if not finding.evidence:
        raise HTTPException(status_code=422, detail="Finding evidence is required")
    session.add(finding)
    session.commit()
    session.refresh(finding)
    return _finding_payload(finding)


@app.patch("/api/photos/{photo_id}")
def review_photo(
    photo_id: int,
    payload: PhotoReview,
    session: Session = Depends(get_session),
):
    photo = _photo_or_404(session, photo_id)
    photo.stage_confirmed = payload.stage_confirmed
    session.add(photo)
    session.commit()
    session.refresh(photo)
    return _photo_payload(session, photo)


@app.get("/api/projects/{project_id}/priorities")
def project_priorities(project_id: int, session: Session = Depends(get_session)):
    _project_or_404(session, project_id)
    zones = session.exec(select(Zone).where(Zone.project_id == project_id)).all()
    priorities = []
    now = datetime.now(timezone.utc)
    for zone in zones:
        photos = session.exec(
            select(SitePhoto).where(
                SitePhoto.zone_id == zone.id, SitePhoto.analysis_status == "done"
            ).order_by(SitePhoto.taken_at.desc())
        ).all()
        if not photos:
            priorities.append({
                "zone_id": zone.id, "zone_name": zone.name, "priority": "NOT ASSESSED",
                "score": None, "reasons": [], "photo_id": None, "stale": False,
            })
            continue
        photo = photos[0]
        findings = session.exec(select(Finding).where(Finding.photo_id == photo.id)).all()
        result = risk_score([{
            "type": finding.type, "confidence": finding.confidence,
            "status": finding.status, "source": finding.source,
        } for finding in findings])
        taken_at = photo.taken_at
        if taken_at.tzinfo is None:
            taken_at = taken_at.replace(tzinfo=timezone.utc)
        priorities.append({
            "zone_id": zone.id, "zone_name": zone.name,
            "priority": result["priority"], "score": result["score"],
            "reasons": [_finding_payload(f) for f in findings if f.status != "rejected"],
            "photo_id": photo.id, "stale": (now - taken_at).days > 7,
        })
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "NOT ASSESSED": 3}
    return sorted(
        priorities,
        key=lambda item: (
            order[item["priority"]],
            -(item["score"] or 0),
        ),
    )


@app.post("/api/changes", status_code=201)
def compare_photos(payload: ChangeRequest, session: Session = Depends(get_session)):
    before = _photo_or_404(session, payload.before_photo_id)
    after = _photo_or_404(session, payload.after_photo_id)
    before_zone = session.get(Zone, before.zone_id)
    after_zone = session.get(Zone, after.zone_id)
    if before_zone is None or after_zone is None or before.zone_id != after.zone_id:
        raise HTTPException(status_code=422, detail="Compare photos from the same zone only")
    if before.id == after.id:
        raise HTTPException(status_code=422, detail="Choose two different photos to compare")
    before_image = cv2.imread(before.file_path)
    after_image = cv2.imread(after.file_path)
    if before_image is None or after_image is None:
        raise HTTPException(status_code=404, detail="A photo file is missing or unreadable")
    result = detect_changes(before_image, after_image)
    change = ChangeResult(
        before_photo_id=before.id, after_photo_id=after.id,
        status=result["status"], changed_fraction=result.get("changed_fraction"),
        regions_json=json.dumps(result.get("regions", [])),
    )
    session.add(change)
    session.commit()
    session.refresh(change)
    return {
        "id": change.id, "status": change.status,
        "message": (
            "These photos may not share the same viewpoint. Choose photos from the same spot."
            if change.status == "viewpoint_mismatch" else None
        ),
        "changed_fraction": change.changed_fraction,
        "regions": json.loads(change.regions_json),
    }


@app.get("/api/projects/{project_id}/zones/{zone_id}/report")
def inspection_report(project_id: int, zone_id: int, session: Session = Depends(get_session)):
    _project_or_404(session, project_id)
    zone = _zone_or_404(session, zone_id)
    if zone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Zone not found in this project")
    photos = session.exec(
        select(SitePhoto).where(SitePhoto.zone_id == zone_id)
        .order_by(SitePhoto.taken_at.desc())
    ).all()
    report_rows = []
    for photo in photos:
        findings = session.exec(select(Finding).where(Finding.photo_id == photo.id)).all()
        report_rows.append({
            "photo": _photo_payload(session, photo),
            "confirmed": [_finding_payload(f) for f in findings if f.status == "confirmed"],
            "unverified": [_finding_payload(f) for f in findings if f.status == "unverified"],
        })
    return {
        "project": _project_or_404(session, project_id),
        "zone": zone, "photos": report_rows,
        "disclaimer": "Decision support only. Not a safety certification.",
    }
