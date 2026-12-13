from datetime import datetime
from pydantic import BaseModel, Field


class EngagementCreate(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    industry: str | None = None
    is_sample: bool = False


class DocumentOut(BaseModel):
    id: str
    source_id: str
    filename: str
    content_type: str | None
    size_bytes: int
    sha256: str | None
    description: str | None
    fetched_at: datetime

    model_config = {"from_attributes": True}


class SectionStateOut(BaseModel):
    section_id: str
    selected: bool
    status: str | None
    body: str | None


class EngagementOut(BaseModel):
    id: str
    name: str
    industry: str | None
    status: str
    is_sample: bool
    created_at: datetime
    imported: list[str]
    coverage: int
    documents: list[DocumentOut]

    model_config = {"from_attributes": True}


class SectionPatch(BaseModel):
    selected: bool | None = None
    body: str | None = None


class ExceptionPatch(BaseModel):
    status: str | None = None   # open | accepted | explained | dismissed
    note: str | None = None


class MappingPatch(BaseModel):
    concept: str | None = None
    confirmed: bool | None = None


class UploadStart(BaseModel):
    filename: str
    source_id: str
    description: str | None = None
    content_type: str = "application/pdf"
