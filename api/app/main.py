import hashlib
import os

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import catalog, models, schemas, storage
from .analysis.dashboard import build as build_dashboard
from .checks.rules import normalise
from .llm.client import DEFAULT_MODEL, LLMUnavailable, available as llm_available
from .llm.mapper import propose as propose_concepts
from .extract.pipeline import run_extraction
from .db import Base, engine, get_db

# Browsers that may call the API. Set CORS_ORIGINS in deployment.
ORIGINS = [o.strip() for o in os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

Base.metadata.create_all(engine)

app = FastAPI(title="DiligenceDesk API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- helpers -------------------------------------------------------------

def _get(db: Session, eid: str) -> models.Engagement:
    e = db.get(models.Engagement, eid)
    if not e:
        raise HTTPException(404, "Engagement not found")
    return e


def _imported(db: Session, eid: str) -> list[str]:
    rows = db.execute(
        select(models.Document.source_id).where(models.Document.engagement_id == eid).distinct()
    ).scalars().all()
    return sorted(rows)


def _out(db: Session, e: models.Engagement) -> schemas.EngagementOut:
    imported = _imported(db, e.id)
    return schemas.EngagementOut(
        id=e.id, name=e.name, industry=e.industry, status=e.status,
        is_sample=e.is_sample, created_at=e.created_at,
        imported=imported,
        coverage=catalog.coverage(imported),
        documents=[schemas.DocumentOut.model_validate(d) for d in e.documents],
    )


# --- catalogue -----------------------------------------------------------

@app.get("/meta/sources")
def get_sources():
    return catalog.SOURCES


@app.get("/meta/sections")
def get_sections():
    return catalog.SECTIONS


@app.get("/meta/industries")
def get_industries():
    return catalog.INDUSTRIES


# --- engagements ---------------------------------------------------------

@app.post("/engagements", response_model=schemas.EngagementOut, status_code=201)
def create_engagement(payload: schemas.EngagementCreate, db: Session = Depends(get_db)):
    e = models.Engagement(
        name=payload.name.strip(), industry=payload.industry, is_sample=payload.is_sample
    )
    db.add(e)
    db.flush()
    for sid, selected in catalog.default_selection().items():
        db.add(models.SectionState(engagement_id=e.id, section_id=sid, selected=selected))
    db.commit()
    db.refresh(e)
    return _out(db, e)


@app.get("/engagements", response_model=list[schemas.EngagementOut])
def list_engagements(db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.Engagement).order_by(models.Engagement.created_at.desc())
    ).scalars().all()
    return [_out(db, e) for e in rows]


@app.get("/engagements/{eid}", response_model=schemas.EngagementOut)
def get_engagement(eid: str, db: Session = Depends(get_db)):
    return _out(db, _get(db, eid))


@app.delete("/engagements/{eid}", status_code=204)
def delete_engagement(eid: str, db: Session = Depends(get_db)):
    db.delete(_get(db, eid))
    db.commit()


# --- documents -----------------------------------------------------------

@app.post("/engagements/{eid}/documents", response_model=list[schemas.DocumentOut], status_code=201)
async def upload_documents(
    eid: str,
    source_id: str = Form(...),
    description: str | None = Form(None),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    _get(db, eid)
    if source_id not in catalog.SOURCE_IDS:
        raise HTTPException(422, f"Unknown source_id '{source_id}'")

    # Enforced here as well as in the UI: an unclassified file is useless to a
    # reviewer without a description.
    if source_id in catalog.REQUIRE_DESCRIPTION and not (description or "").strip():
        raise HTTPException(422, f"A description is required for '{source_id}' uploads")

    saved: list[models.Document] = []
    for f in files:
        body = await f.read()
        doc = models.Document(
            engagement_id=eid,
            source_id=source_id,
            filename=f.filename or "untitled",
            content_type=f.content_type,
            size_bytes=len(body),
            sha256=hashlib.sha256(body).hexdigest(),
            description=(description or "").strip() or None,
        )
        db.add(doc)
        db.flush()  # the id is generated on insert, and the key depends on it
        doc.storage_path = storage.put(f"{eid}/{doc.id}__{doc.filename}", body)
        saved.append(doc)

    db.commit()
    return [schemas.DocumentOut.model_validate(d) for d in saved]


@app.post("/engagements/{eid}/uploads/start", status_code=201)
def start_upload(eid: str, payload: schemas.UploadStart, db: Session = Depends(get_db)):
    """Hand back a URI the browser can send the file straight to.

    Cloud Run caps an HTTP/1 request body at 32 MiB and annual reports
    routinely exceed it, so large files never pass through the API at all.
    """
    _get(db, eid)
    if payload.source_id not in catalog.SOURCE_IDS:
        raise HTTPException(422, f"Unknown source_id '{payload.source_id}'")
    if payload.source_id in catalog.REQUIRE_DESCRIPTION and not (payload.description or "").strip():
        raise HTTPException(422, f"A description is required for '{payload.source_id}' uploads")
    if storage.BACKEND != "gcs":
        raise HTTPException(409, "direct upload needs STORAGE_BACKEND=gcs")

    doc = models.Document(
        engagement_id=eid, source_id=payload.source_id,
        filename=payload.filename, content_type=payload.content_type,
        description=(payload.description or "").strip() or None,
    )
    db.add(doc)
    db.flush()
    key = f"{eid}/{doc.id}__{doc.filename}"
    try:
        uri = storage.start_resumable_upload(key, payload.content_type)
    except Exception as exc:
        raise HTTPException(502, f"could not open an upload session: {exc}") from exc
    doc.storage_path = f"gs://{storage.GCS_BUCKET}/{key}"
    db.commit()
    return {"document_id": doc.id, "upload_uri": uri}


@app.post("/documents/{doc_id}/complete", response_model=schemas.DocumentOut)
def complete_upload(doc_id: str, db: Session = Depends(get_db)):
    """Confirm the object landed, and record what actually arrived."""
    doc = db.get(models.Document, doc_id)
    if not doc or not doc.storage_path:
        raise HTTPException(404, "Document not found")
    key = doc.storage_path.split("/", 3)[-1]
    try:
        info = storage.object_info(key)
    except Exception as exc:
        raise HTTPException(409, f"object not found in storage: {exc}") from exc
    doc.size_bytes = int(info.get("size", 0))
    # GCS reports an MD5, but every document uploaded through the API carries a
    # hex SHA-256 — storing a different digest here would make the column mean
    # two things. Streaming the object back also proves it is readable before
    # extraction depends on it.
    digest = hashlib.sha256()
    with storage.as_local_file(doc.storage_path) as path:
        with open(path, "rb") as handle:
            while chunk := handle.read(1 << 20):
                digest.update(chunk)
    doc.sha256 = digest.hexdigest()
    db.commit()
    return schemas.DocumentOut.model_validate(doc)


@app.post("/engagements/{eid}/connect/{source_id}", response_model=schemas.EngagementOut)
def connect_source(eid: str, source_id: str, db: Session = Depends(get_db)):
    """Placeholder for fetch-type sources (MCA, GST, Tally, tax) until the
    real connectors land. Records a stub document so coverage reacts."""
    e = _get(db, eid)
    if source_id not in catalog.SOURCE_IDS:
        raise HTTPException(422, f"Unknown source_id '{source_id}'")
    db.add(models.Document(
        engagement_id=eid, source_id=source_id,
        filename=f"{source_id}-fetch-stub", description="Placeholder — connector not yet wired",
    ))
    db.commit()
    db.refresh(e)
    return _out(db, e)


@app.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    doc = db.get(models.Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    storage.delete(doc.storage_path)
    db.delete(doc)
    db.commit()


# --- sections ------------------------------------------------------------

@app.get("/engagements/{eid}/sections", response_model=list[schemas.SectionStateOut])
def get_sections_state(eid: str, db: Session = Depends(get_db)):
    _get(db, eid)
    imported = _imported(db, eid)
    rows = {
        s.section_id: s
        for s in db.execute(
            select(models.SectionState).where(models.SectionState.engagement_id == eid)
        ).scalars().all()
    }
    out = []
    for node, _parent, _depth in catalog.walk():
        st = rows.get(node["id"])
        out.append(schemas.SectionStateOut(
            section_id=node["id"],
            selected=st.selected if st else True,
            status=catalog.fill_status(node, imported),
            body=st.body if st else None,
        ))
    return out


@app.patch("/engagements/{eid}/sections/{section_id}", response_model=schemas.SectionStateOut)
def patch_section(eid: str, section_id: str, payload: schemas.SectionPatch,
                  db: Session = Depends(get_db)):
    _get(db, eid)
    node = next((n for n, _p, _d in catalog.walk() if n["id"] == section_id), None)
    if node is None:
        raise HTTPException(404, "Unknown section")
    st = db.execute(
        select(models.SectionState).where(
            models.SectionState.engagement_id == eid,
            models.SectionState.section_id == section_id,
        )
    ).scalars().first()
    if st is None:
        st = models.SectionState(engagement_id=eid, section_id=section_id)
        db.add(st)
    if payload.selected is not None:
        st.selected = payload.selected
    if payload.body is not None:
        st.body = payload.body
    db.commit()
    return schemas.SectionStateOut(
        section_id=section_id, selected=st.selected,
        status=catalog.fill_status(node, _imported(db, eid)), body=st.body,
    )


# --- extraction ----------------------------------------------------------

@app.post("/engagements/{eid}/extract", status_code=202)
def start_extraction(eid: str, background: BackgroundTasks, db: Session = Depends(get_db)):
    e = _get(db, eid)
    e.status = "extracting"
    db.commit()
    background.add_task(run_extraction, eid)
    return {"status": "extracting"}


@app.get("/engagements/{eid}/facts")
def get_facts(eid: str, statement: str | None = None, db: Session = Depends(get_db)):
    _get(db, eid)
    q = select(models.Fact).where(models.Fact.engagement_id == eid)
    rows = db.execute(q).scalars().all()
    if statement:
        rows = [f for f in rows if (f.extracted_by or "").endswith(statement)]
    return [
        {"id": f.id, "key": f.key, "period": f.period, "value": f.value,
         "unit": f.unit, "page": f.page, "document_id": f.document_id,
         "statement": (f.extracted_by or "").split(":")[-1],
         "confidence": f.confidence, "verified": f.verified}
        for f in rows
    ]


@app.get("/engagements/{eid}/metrics")
def get_metrics(eid: str, db: Session = Depends(get_db)):
    _get(db, eid)
    rows = db.execute(
        select(models.Metric).where(models.Metric.engagement_id == eid)
    ).scalars().all()
    return [
        {"id": m.id, "concept": m.concept, "period": m.period, "value": m.value,
         "unit": m.unit, "inputs": m.inputs, "formula": m.formula}
        for m in rows
    ]


@app.get("/engagements/{eid}/commentary")
def get_commentary(eid: str, db: Session = Depends(get_db)):
    _get(db, eid)
    rows = db.execute(
        select(models.Narrative).where(models.Narrative.engagement_id == eid)
    ).scalars().all()
    return [
        {"id": n.id, "section_id": n.section_id, "text": n.text,
         "metric_ids": n.metric_ids, "fact_ids": n.fact_ids}
        for n in rows
    ]


@app.get("/engagements/{eid}/dashboard")
def get_dashboard(eid: str, db: Session = Depends(get_db)):
    _get(db, eid)
    facts = db.execute(
        select(models.Fact).where(models.Fact.engagement_id == eid)).scalars().all()
    metrics = db.execute(
        select(models.Metric).where(models.Metric.engagement_id == eid)).scalars().all()
    return build_dashboard(facts, metrics)


@app.get("/engagements/{eid}/profile")
def get_profile(eid: str, db: Session = Depends(get_db)):
    """Who the company is, who governs it, and who sits on the board."""
    _get(db, eid)
    rows = db.execute(
        select(models.Fact).where(
            models.Fact.engagement_id == eid,
            models.Fact.extracted_by == "narrative_v1",
        )
    ).scalars().all()

    # Several reports may each carry these; the latest document wins.
    order = {d: i for i, d in enumerate(sorted({r.document_id for r in rows if r.document_id}))}
    best: dict[str, models.Fact] = {}
    for r in rows:
        held = best.get(r.concept)
        if held is None or order.get(r.document_id, -1) >= order.get(held.document_id, -1):
            best[r.concept] = r

    company = {c.split(".", 1)[1]: (f.text_value if f.text_value is not None else f.value)
               for c, f in best.items() if c.startswith("info.")}
    governance = {c.split(".", 1)[1]: (f.text_value if f.text_value is not None else f.value)
                  for c, f in best.items() if c.startswith("governance.")}
    directors = sorted(
        ({"din": c.split(".", 1)[1], "name": f.text_value, "age": f.value}
         for c, f in best.items() if c.startswith("director.")),
        key=lambda d: d["name"] or "")
    products = sorted(
        ({"name": f.key, "revenue": f.value, "category": f.section,
          "includes": f.text_value}
         for c, f in best.items() if c.startswith("product.")),
        key=lambda p: -(p["revenue"] or 0))
    return {"company": company, "governance": governance,
            "directors": directors, "products": products}


@app.get("/engagements/{eid}/exceptions")
def get_exceptions(eid: str, db: Session = Depends(get_db)):
    _get(db, eid)
    rows = db.execute(
        select(models.Exception_).where(models.Exception_.engagement_id == eid)
    ).scalars().all()
    order = {"high": 0, "medium": 1, "low": 2}
    rows.sort(key=lambda x: (order.get(x.severity, 3), x.title))
    return [
        {"id": x.id, "rule_id": x.rule_id, "verdict": x.verdict,
         "severity": x.severity, "title": x.title,
         "detail": x.detail, "amount": x.amount, "section_id": x.section_id,
         "fact_ids": x.fact_ids, "status": x.status, "note": x.note}
        for x in rows
    ]


@app.patch("/exceptions/{exception_id}")
def patch_exception(exception_id: str, payload: schemas.ExceptionPatch,
                    db: Session = Depends(get_db)):
    x = db.get(models.Exception_, exception_id)
    if not x:
        raise HTTPException(404, "Exception not found")
    if payload.status is not None:
        if payload.status not in {"open", "accepted", "explained", "dismissed"}:
            raise HTTPException(422, f"Unknown status '{payload.status}'")
        # Dismissing without saying why loses the reasoning a reviewer needs
        # to defend the report later.
        if payload.status == "dismissed" and not (payload.note or x.note or "").strip():
            raise HTTPException(422, "A note is required when dismissing an exception")
        x.status = payload.status
    if payload.note is not None:
        x.note = payload.note.strip() or None
    db.commit()
    return {"id": x.id, "status": x.status, "note": x.note}


# --- concept mapping (model-assisted, reviewer-confirmed) ----------------

@app.post("/engagements/{eid}/map-concepts")
def map_concepts(eid: str, db: Session = Depends(get_db)):
    """Ask the model to map the labels our rules did not recognise.

    Proposals are stored unconfirmed; nothing reaches the figures until a
    reviewer confirms them.
    """
    if not llm_available():
        raise HTTPException(503, "GEMINI_API_KEY is not set")
    _get(db, eid)

    facts = db.execute(
        select(models.Fact).where(models.Fact.engagement_id == eid)).scalars().all()
    known = {
        (m.label_norm, m.section)
        for m in db.execute(select(models.ConceptMapping)).scalars().all()
    }
    unmapped = sorted({
        (f.key.strip(), f.section) for f in facts
        if not f.concept and (f.extracted_by or "").startswith("pdf_layout")
        and (normalise(f.key.strip()), f.section) not in known
    })
    if not unmapped:
        return {"proposed": 0, "labels": 0, "usage": {}}

    try:
        result = propose_concepts(unmapped)
    except LLMUnavailable as exc:
        raise HTTPException(502, f"model call failed: {exc}") from exc

    for (label, section), concept in result["mappings"].items():
        db.add(models.ConceptMapping(
            label_norm=normalise(label), label=label, section=section,
            concept=concept, source="llm", model=DEFAULT_MODEL, confirmed=False))
    db.commit()
    return {"proposed": len(result["mappings"]), "labels": len(unmapped),
            "usage": result["usage"]}


@app.get("/concept-mappings")
def list_concept_mappings(db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.ConceptMapping).order_by(models.ConceptMapping.created_at.desc())
    ).scalars().all()
    return [{"id": m.id, "label": m.label, "section": m.section, "concept": m.concept,
             "source": m.source, "model": m.model, "confirmed": m.confirmed}
            for m in rows]


@app.patch("/concept-mappings/{mapping_id}")
def patch_concept_mapping(mapping_id: str, payload: schemas.MappingPatch,
                          db: Session = Depends(get_db)):
    m = db.get(models.ConceptMapping, mapping_id)
    if not m:
        raise HTTPException(404, "Mapping not found")
    if payload.concept is not None:
        m.concept = payload.concept
        m.source = "reviewer"
    if payload.confirmed is not None:
        m.confirmed = payload.confirmed
    db.commit()
    return {"id": m.id, "concept": m.concept, "confirmed": m.confirmed, "source": m.source}


@app.get("/")
def root():
    """A bare URL hitting a 404 reads as broken, so say what this is."""
    return {
        "service": "Arth Drishti API",
        "description": "Financial due diligence from Indian annual reports",
        "docs": "/docs",
        "health": "/health",
        "note": "This is the API. The interface is deployed separately.",
    }


@app.get("/health")
def health():
    return {"ok": True}
