"""Ingest annual reports into an engagement, extract facts, run the checks.

Usage:  python -m scripts.ingest "ITC Limited" ../ITC-Report-and-Accounts-*.pdf
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

from app.db import Base, SessionLocal, engine
from app import storage
from app.extract.pipeline import run_extraction
from app.models import Document, Engagement, Exception_, Fact, SectionState
from app.catalog import default_selection

STORAGE = pathlib.Path(__file__).resolve().parent.parent / "storage"


def ingest(name: str, paths: list[str]) -> None:
    Base.metadata.create_all(engine)
    db = SessionLocal()

    eng = Engagement(name=name, industry="FMCG", status="extracted")
    db.add(eng)
    db.flush()
    for sid, selected in default_selection().items():
        db.add(SectionState(engagement_id=eng.id, section_id=sid, selected=selected))

    dest = STORAGE / eng.id
    dest.mkdir(parents=True, exist_ok=True)

    for path in sorted(paths):
        src = pathlib.Path(path)
        body = src.read_bytes()
        doc = Document(
            engagement_id=eng.id, source_id="fs", filename=src.name,
            content_type="application/pdf", size_bytes=len(body),
            sha256=hashlib.sha256(body).hexdigest(),
        )
        db.add(doc)
        db.flush()
        doc.storage_path = storage.put(f"{eng.id}/{doc.id}__{src.name}", body)

        print(f"  registered {src.name}")
    db.commit()

    run_extraction(eng.id)

    # run_extraction already stored facts, metrics and exceptions
    facts = db.query(Fact).filter(Fact.engagement_id == eng.id).all()
    findings = db.query(Exception_).filter(Exception_.engagement_id == eng.id).all()

    mapped = [f for f in facts if f.concept]
    dupes = len(mapped) - len({(f.concept, f.variant, f.period, f.document_id) for f in mapped})
    print(f"\nengagement  {eng.id}")
    print(f"documents   {len(paths)}")
    print(f"facts       {len(facts)}  ({sum(1 for f in facts if f.concept)} mapped to concepts)")
    print(f"subtotals   {sum(1 for f in facts if f.is_subtotal)}")
    print(f"duplicates  {dupes}  (same concept+variant+period+document, mapped only)")
    print(f"periods     {sorted({f.period for f in facts if f.period})}")
    print(f"exceptions  {len(findings)}")
    for f in findings:
        print(f"  [{f.severity}] {f.title}")
        print(f"        {f.detail}")
    db.close()


if __name__ == "__main__":
    ingest(sys.argv[1], sys.argv[2:])
