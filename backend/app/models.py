from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Project(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=1, max_length=120)
    location: str = Field(default="", max_length=200)
    created_at: datetime = Field(default_factory=utc_now)


class Zone(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    name: str = Field(min_length=1, max_length=120)
    created_at: datetime = Field(default_factory=utc_now)


class SitePhoto(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    zone_id: int = Field(foreign_key="zone.id", index=True)
    file_path: str
    taken_at: datetime = Field(default_factory=utc_now, index=True)
    stage_suggested: Optional[str] = None
    stage_confirmed: Optional[str] = None
    analysis_status: str = Field(default="uploaded", index=True)
    analysis_error: Optional[str] = None


class Finding(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    photo_id: int = Field(foreign_key="sitephoto.id", index=True)
    type: str = Field(index=True)
    source: str
    confidence: float = Field(ge=0, le=1)
    box_json: Optional[str] = None
    evidence: Optional[str] = None
    status: str = Field(default="unverified", index=True)
    person_index: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    note: Optional[str] = None


class ChangeResult(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    before_photo_id: int = Field(foreign_key="sitephoto.id", index=True)
    after_photo_id: int = Field(foreign_key="sitephoto.id", index=True)
    status: str
    changed_fraction: Optional[float] = None
    regions_json: str = "[]"
    created_at: datetime = Field(default_factory=utc_now)
