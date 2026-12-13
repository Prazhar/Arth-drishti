"""Deterministic checks over the fact store.

Every rule returns one of three verdicts, never a silent pass:

  FAIL     the check ran and the numbers disagree
  BLOCKED  the check could not run — an input it needs was never extracted
  (pass)   the check ran and agreed, so nothing is emitted

The distinction matters more than it sounds. A check whose inputs are missing
used to look exactly like a check that passed, which produced false
confidence twice: a balance-sheet identity test ran with no inputs on one
filer, and liquidity ratios silently disappeared on another. An extraction
that finds nothing must look like a failure, not like a clean report.
"""
from __future__ import annotations

import re
from collections import defaultdict

TOLERANCE_NOISE = 0.01   # crore — below this is rounding
TOLERANCE_ABS = 1.00     # crore — material in its own right, whatever the base
TOLERANCE_REL = 0.001    # 0.1% of the larger side


def normalise(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


FAIL = "fail"
BLOCKED = "blocked"

# Without these a report cannot be meaningfully analysed, so their absence is
# reported as an incomplete extraction rather than as an empty section.
ANCHORS = {
    "pl.revenue": "revenue from operations",
    "assets.total": "total assets",
    "equity.total": "total equity",
}


def _blocked(rule_id: str, title: str, detail: str, section_id: str | None = None) -> dict:
    return dict(rule_id=rule_id, verdict=BLOCKED, severity="high",
                section_id=section_id, title=title, detail=detail, amount=None)


def _material(a: float, b: float) -> bool:
    """Material if it is big in absolute terms OR big relative to the base.

    The relative test alone is useless on large companies: a 2.06 crore
    restatement of ITC's 74,238 crore revenue is 0.003%, well under any
    sensible percentage threshold, and still 20 million rupees.
    """
    diff = abs(a - b)
    if diff <= TOLERANCE_NOISE:
        return False
    if diff >= TOLERANCE_ABS:
        return True
    scale = max(abs(a), abs(b), 1.0)
    return diff / scale > TOLERANCE_REL


def check_balance_sheet_balances(facts) -> list[dict]:
    """Total assets must equal total equity and liabilities, per period."""
    by_period: dict[str, dict[str, float]] = defaultdict(dict)
    for f in facts:
        key = normalise(f.key)
        if "total_assets" in key:
            by_period[f.period]["assets"] = f.value
        elif "total_equity_and_liabilities" in key:
            by_period[f.period]["liabilities"] = f.value

    out = []
    for period, sides in sorted(by_period.items()):
        missing = [n for n in ("assets", "liabilities") if n not in sides]
        if missing:
            out.append(_blocked(
                "bs_balances",
                f"Balance sheet could not be checked for {period}",
                f"not extracted: {', '.join(missing)}", "afs-bs"))
            continue
        a, l = sides["assets"], sides["liabilities"]
        if _material(a, l):
            out.append(dict(
                rule_id="bs_balances", verdict=FAIL, severity="high", section_id="afs-bs",
                title=f"Balance sheet does not balance in {period}",
                detail=f"Total assets {a:,.2f} vs total equity and liabilities {l:,.2f}",
                amount=round(a - l, 2),
            ))
    return out


def check_restatements(facts) -> list[dict]:
    """Same line item, same period, different value in different reports.

    A figure reported as a comparative in one year's accounts should match the
    figure reported for that year in its own accounts. Where it does not, the
    company has restated without us being told.
    """
    groups: dict[tuple[str, str], list] = defaultdict(list)
    for f in facts:
        if f.value is None or not f.period:
            continue
        # Unmapped lines (mostly other-comprehensive-income detail) are too
        # ambiguous to compare across reports.
        if not f.concept or f.concept.startswith("printed."):
            continue
        # The concept is group-aware, so current-asset "Investments" no longer
        # collides with the non-current line of the same name; the variant keeps
        # continuing and discontinued operations apart.
        groups[(f"{f.concept}/{f.variant or ''}", f.period)].append(f)

    out = []
    for (key, period), rows in sorted(groups.items()):
        by_doc = {}
        for r in rows:
            by_doc.setdefault(r.document_id, r)
        if len(by_doc) < 2:
            continue
        values = [(d, r.value) for d, r in by_doc.items()]
        base_doc, base = values[0]
        for other_doc, other in values[1:]:
            if _material(base, other):
                out.append(dict(
                    rule_id="restatement", verdict=FAIL, severity="high", section_id="afs",
                    title=f"{rows[0].key} for {period} differs between reports",
                    detail=(f"{base:,.2f} in one report vs {other:,.2f} in another "
                            f"— difference {other - base:,.2f}"),
                    amount=round(other - base, 2),
                    fact_ids=[by_doc[base_doc].id, by_doc[other_doc].id],
                ))
                break
    return out


IDENTITIES = [
    ("assets.total", ["assets.noncurrent.total", "assets.current.total"], "total assets"),
    ("liabilities_and_equity.total",
     ["equity.total", "liabilities.noncurrent.total", "liabilities.current.total"],
     "total equity and liabilities"),
]


def check_balance_sheet_identity(facts) -> list[dict]:
    """Our group subtotals must add up to the total printed on the page.

    This is a check on the parser as much as on the accounts. If a line item
    is missed, the group it belongs to comes up short and every ratio built on
    that group is quietly wrong — so it has to fail loudly instead.
    """
    index: dict[tuple, float] = {}
    for f in facts:
        if f.concept and f.value is not None:
            index.setdefault((f.concept, f.period, f.document_id), f.value)

    # Narrative facts (CIN, auditor, registered office) carry no period. A
    # balance-sheet identity has no meaning without one, so they must not
    # manufacture a period to check.
    keys = {(p, d) for (_c, p, d) in index if p}
    out = []
    for period, doc in sorted(keys, key=lambda k: (str(k[0]), str(k[1]))):
        for total_concept, parts, label in IDENTITIES:
            total = index.get((total_concept, period, doc))
            values = [index.get((c, period, doc)) for c in parts]
            absent = [c for c, v in zip(parts, values) if v is None]
            if total is None or absent:
                # Never skip quietly: a check with no inputs is not a pass.
                lacking = ([total_concept] if total is None else []) + absent
                out.append(_blocked(
                    "bs_identity",
                    f"{label.capitalize()} could not be reconciled for {period}",
                    f"not extracted: {', '.join(lacking)}", "afs-bs"))
                continue
            summed = sum(values)
            if not _material(summed, total):
                continue
            out.append(dict(
                rule_id="bs_identity", verdict=FAIL, severity="high", section_id="afs-bs",
                title=f"Extracted groups do not add up to {label} for {period}",
                detail=(f"the groups sum to {summed:,.2f} against {total:,.2f} printed "
                        f"— a line item is being missed or double-counted"),
                amount=round(summed - total, 2),
            ))
    return out


def check_anchors(facts) -> list[dict]:
    """Did extraction find the figures without which nothing else is meaningful?

    A document that yields a handful of facts should not render as a confident
    report with empty sections — it should say that extraction failed.
    """
    found = {f.concept for f in facts if f.concept and f.value is not None}
    missing = [name for concept, name in ANCHORS.items() if concept not in found]
    if not missing:
        return []
    return [_blocked(
        "extraction_incomplete",
        "Extraction did not find the core financial statements",
        f"missing: {', '.join(missing)}. The statements were probably not located — "
        f"a scanned PDF with no text layer, a consolidated-only report, or a layout "
        f"not yet handled.")]


ALL_RULES = [check_anchors, check_balance_sheet_balances, check_restatements,
             check_balance_sheet_identity]


def run_all(facts) -> list[dict]:
    found = []
    for rule in ALL_RULES:
        found.extend(rule(facts))
    return found
