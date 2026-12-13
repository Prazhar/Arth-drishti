"""Run extraction + checks for an engagement, in the background."""
from __future__ import annotations

import os
import re
import traceback

from sqlalchemy import delete, select

from app.checks import rules
from app import storage
from app.db import SessionLocal
from app.extract.concepts import DERIVED, concept_for, variant_for
from app.extract.llm_statements import parse_with_llm
from app.extract.narrative import business_overview, extract as extract_narrative
from app.llm.client import available as llm_available
from app.extract.statements import pdf_to_pages, parse_pages
from app.analysis.commentary import generate as generate_commentary
from app.analysis.metrics import compute as compute_metrics
from app.models import (ConceptMapping, Document, Engagement, Exception_, Fact,
                        Metric, Narrative)


def _narrative_facts(engagement_id: str, doc, pages: list[str]) -> list[Fact]:
    """Company identity, governance and directors — stored as facts so each
    carries the document it came from, like every other number here."""
    n = extract_narrative(pages)
    rows: list[tuple[str, float | None, str | None]] = [
        ("info.cin", None, n.cin),
        ("info.incorporated", n.incorporated, None),
        ("info.state", None, n.state),
        ("info.company_type", None, n.company_type),
        ("info.listing", None, "Listed" if n.listed else "Unlisted" if n.listed is not None else None),
        ("info.registered_office", None, n.registered_office),
        ("info.website", None, n.website),
        ("info.auditor", None, n.auditor),
        ("governance.board_meetings", n.board_meetings, None),
        ("governance.board_size", len(n.directors) or None, None),
        ("governance.excerpt", None, n.governance or None),
        ("info.business_overview", None, business_overview(n)),
        ("info.source_pages", None,
         f"front pages 1-{n.page_hints.get('front_pages', [1, 1])[1]}"
         + (f"; corporate governance from page {n.page_hints['governance_page']}"
            if n.page_hints.get("governance_page") else "")
         + (f"; management discussion from page {n.page_hints['mdna_page']}"
            if n.page_hints.get("mdna_page") else "")),
    ]
    facts = [
        Fact(engagement_id=engagement_id, key=concept, concept=concept,
             value=value, text_value=text, document_id=doc.id,
             extracted_by="narrative_v1", confidence=0.8)
        for concept, value, text in rows if value is not None or text
    ]
    facts += [
        Fact(engagement_id=engagement_id, key=p.name,
             concept=f"product.{re.sub(r'[^a-z0-9]+', '_', p.name.lower()).strip('_')[:60]}",
             value=p.value, text_value=p.includes, section=p.category,
             unit="INR_crore", document_id=doc.id,
             extracted_by="narrative_v1", confidence=0.8)
        for p in n.products
    ]
    facts += [
        Fact(engagement_id=engagement_id, key=d.name, concept=f"director.{d.din}",
             value=d.age, text_value=d.name, unit="DIN", document_id=doc.id,
             extracted_by="narrative_v1", confidence=0.8)
        for d in n.directors
    ]
    return facts


def run_extraction(engagement_id: str) -> None:
    db = SessionLocal()
    try:
        eng = db.get(Engagement, engagement_id)
        if eng is None:
            return
        eng.status = "extracting"
        db.commit()

        # re-extraction replaces whatever was there before
        db.execute(delete(Fact).where(Fact.engagement_id == engagement_id))
        db.execute(delete(Exception_).where(Exception_.engagement_id == engagement_id))
        db.execute(delete(Metric).where(Metric.engagement_id == engagement_id))
        db.execute(delete(Narrative).where(Narrative.engagement_id == engagement_id))
        db.commit()

        learned = {
            (m.label_norm, m.section): m.concept
            for m in db.execute(
                select(ConceptMapping).where(ConceptMapping.confirmed.is_(True))
            ).scalars().all()
        }

        docs = db.execute(
            select(Document).where(
                Document.engagement_id == engagement_id,
                Document.source_id == "fs",
            )
        ).scalars().all()

        # Board composition, auditors and the registered office describe the
        # company *now*, so they come from the most recent report only —
        # otherwise four years of reports pile up four boards' worth of
        # directors, each with a different age.
        newest = max(docs, key=lambda d: (d.filename or "", d.fetched_at), default=None)

        for doc in docs:
            if not doc.storage_path or not doc.filename.lower().endswith(".pdf"):
                continue
            try:
                with storage.as_local_file(doc.storage_path) as local:
                    pages = pdf_to_pages(local)
                parsed = parse_pages(pages)
                sources = {k: "pdf_layout_v1" for k in parsed}

                # Where the deterministic parser found nothing, the layout is
                # one it has not been taught. Fall back to the model rather
                # than returning an empty statement. On layouts it does handle
                # the parser is free, instant and reproducible, so it stays
                # first — see app/extract/llm_statements.py.
                mode = os.getenv("EXTRACTOR", "auto")
                if mode != "deterministic" and llm_available():
                    for kind in ("balance_sheet", "profit_loss"):
                        if mode == "llm" or not parsed[kind].items:
                            attempt = parse_with_llm(pages, kind)
                            if attempt.items:
                                parsed[kind] = attempt
                                sources[kind] = "llm_v1"
            except Exception:
                traceback.print_exc()
                continue

            if doc is newest:
                for fact in _narrative_facts(engagement_id, doc, pages):
                    db.add(fact)
            for kind, st in parsed.items():
                for item in st.items:
                    for period, value in ((st.current_year, item.current),
                                          (st.prior_year, item.prior)):
                        if value is None or not period:
                            continue
                        db.add(Fact(
                            engagement_id=engagement_id,
                            key=item.label, period=period, value=value,
                            concept=concept_for(item.label, item.section, learned),
                            variant=variant_for(item.label),
                            section=item.section, is_subtotal=item.is_subtotal,
                            raw_line=item.raw,
                            unit="INR_crore", document_id=doc.id, page=item.page,
                            extracted_by=f"{sources.get(kind, 'pdf_layout_v1')}:{kind}",
                            confidence=0.9 if sources.get(kind) == "pdf_layout_v1" else 0.75,
                        ))
        db.commit()

        facts = db.execute(
            select(Fact).where(Fact.engagement_id == engagement_id)
        ).scalars().all()

        for fact in _derived_facts(engagement_id, facts):
            db.add(fact)
        db.commit()

        facts = db.execute(
            select(Fact).where(Fact.engagement_id == engagement_id)
        ).scalars().all()

        for d in compute_metrics(facts):
            db.add(Metric(
                engagement_id=engagement_id, concept=d.concept, period=d.period,
                value=d.value, unit=d.unit, inputs=d.inputs, formula=d.formula,
            ))
        db.commit()

        for finding in rules.run_all(facts):
            db.add(Exception_(engagement_id=engagement_id, **finding))
        db.commit()

        metrics = db.execute(
            select(Metric).where(Metric.engagement_id == engagement_id)).scalars().all()
        found = db.execute(
            select(Exception_).where(Exception_.engagement_id == engagement_id)).scalars().all()
        for s in generate_commentary(metrics, found, facts):
            db.add(Narrative(
                engagement_id=engagement_id, section_id=s.section_id, text=s.text,
                metric_ids=s.metric_ids, fact_ids=s.fact_ids,
            ))

        eng.status = "ready"
        db.commit()
    except Exception:
        traceback.print_exc()
        eng = db.get(Engagement, engagement_id)
        if eng:
            eng.status = "error"
            db.commit()
    finally:
        db.close()


def _derived_facts(engagement_id: str, facts) -> list[Fact]:
    """Totals rebuilt from their components, for filers that omit the total.

    Asian Paints prints revenue only as products / services / other operating
    and never sums them, so `pl.revenue` — an anchor concept — was missing and
    the whole P&L read as unextracted. Only filled where the total itself was
    not extracted for that period and document, so a filer that prints both is
    never double-counted.
    """
    present: set[tuple[str, str, str]] = set()
    parts: dict[tuple[str, str], list] = {}
    for f in facts:
        if not f.concept or f.value is None or not f.period:
            continue
        present.add((f.concept, f.period, f.document_id))
        parts[(f.concept, f.period, f.document_id)] = f

    out: list[Fact] = []
    for total, components in DERIVED:
        keys = {(p, d) for (c, p, d) in present if c in components}
        for period, doc in sorted(keys):
            if (total, period, doc) in present:
                continue
            rows = [parts[(c, period, doc)] for c in components
                    if (c, period, doc) in parts]
            if not rows:
                continue
            out.append(Fact(
                engagement_id=engagement_id, key=f"{total} (derived)",
                period=period, value=round(sum(r.value for r in rows), 2),
                concept=total, section=rows[0].section, is_subtotal=True,
                raw_line=f"computed: sum of {', '.join(r.key for r in rows)}",
                unit=rows[0].unit, document_id=doc, page=rows[0].page,
                extracted_by="derived_v1", confidence=0.85,
            ))
    return out
