from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

Stage = Literal[
    "excavation", "foundation", "structural_frame", "masonry",
    "roofing", "finishing", "unclear",
]
FindingType = Literal[
    "no_helmet", "no_vest", "no_boots", "no_gloves", "no_goggle",
    "fall_edge", "excavation", "vehicle_proximity",
]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    location: str = Field(default="", max_length=200)


class ZoneCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class FindingReview(BaseModel):
    status: Literal["confirmed", "rejected"]
    note: Optional[str] = Field(default=None, max_length=1000)


class ManualFindingCreate(BaseModel):
    type: FindingType
    evidence: str = Field(min_length=1, max_length=1000)


class PhotoReview(BaseModel):
    stage_confirmed: Stage


class ChangeRequest(BaseModel):
    before_photo_id: int
    after_photo_id: int
