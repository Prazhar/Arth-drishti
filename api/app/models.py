import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, Boolean, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Engagement(Base):
    __tablename__ = "engagements"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(256))
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="intake")
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    documents: Mapped[list["Document"]] = relationship(
        back_populates="engagement", cascade="all, delete-orphan"
    )
    sections: Mapped[list["SectionState"]] = relationship(
        back_populates="engagement", cascade="all, delete-orphan"
    )


class Document(Base):
    """A file or fetched artefact, kept with its provenance."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    source_id: Mapped[str] = mapped_column(String(32), index=True)  # mca | fs | ledger | other ...
    filename: Mapped[str] = mapped_column(String(512))
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    engagement: Mapped[Engagement] = relationship(back_populates="documents")


class Fact(Base):
    """A single extracted value, always carrying where it came from."""

    __tablename__ = "facts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    key: Mapped[str] = mapped_column(String(128), index=True)      # the label as printed
    concept: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    section: Mapped[str | None] = mapped_column(String(64), nullable=True)
    variant: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_subtotal: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    period: Mapped[str | None] = mapped_column(String(16), nullable=True)  # e.g. "FY24"
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)

    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    extracted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SectionState(Base):
    """Per-engagement state for a section of the report."""

    __tablename__ = "section_states"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    section_id: Mapped[str] = mapped_column(String(64), index=True)
    selected: Mapped[bool] = mapped_column(Boolean, default=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    engagement: Mapped[Engagement] = relationship(back_populates="sections")


class Exception_(Base):
    """A reconciliation break or red flag raised by the checks engine."""

    __tablename__ = "exceptions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    rule_id: Mapped[str] = mapped_column(String(64), index=True)
    # fail = the check ran and disagreed; blocked = it could not run at all
    verdict: Mapped[str] = mapped_column(String(16), default="fail")
    severity: Mapped[str] = mapped_column(String(16), default="medium")  # high | medium | low
    title: Mapped[str] = mapped_column(String(512))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    section_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fact_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|accepted|explained|dismissed
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Metric(Base):
    """A derived figure, with the facts it was computed from.

    A metric that cannot name its inputs cannot be shown — the same rule the
    fact store follows, one level up.
    """

    __tablename__ = "metrics"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    concept: Mapped[str] = mapped_column(String(96), index=True)  # e.g. "margin.ebitda"
    period: Mapped[str | None] = mapped_column(String(16), nullable=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(16), default="INR_crore")  # % | x | days | INR_crore
    inputs: Mapped[list | None] = mapped_column(JSON, nullable=True)   # fact ids
    formula: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Narrative(Base):
    """Generated commentary for a section, kept apart from anything a reviewer
    has written themselves so re-extraction never overwrites their words."""

    __tablename__ = "narratives"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    engagement_id: Mapped[str] = mapped_column(ForeignKey("engagements.id"), index=True)
    section_id: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text)
    metric_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    fact_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ConceptMapping(Base):
    """A label the deterministic rules did not recognise, mapped by the model.

    Global rather than per-engagement: "Sundry debtors" means the same thing in
    every filing, so a confirmed mapping is reusable. Nothing is applied until
    a reviewer confirms it — the model proposes, a person decides.
    """

    __tablename__ = "concept_mappings"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    label_norm: Mapped[str] = mapped_column(String(192), index=True)
    label: Mapped[str] = mapped_column(Text)
    section: Mapped[str | None] = mapped_column(String(64), nullable=True)
    concept: Mapped[str] = mapped_column(String(96))
    source: Mapped[str] = mapped_column(String(32), default="llm")
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
