"""Read a financial statement with a language model.

The deterministic parser in `statements.py` handles the layouts it has been
taught. This is what runs when it cannot — an unfamiliar column arrangement, a
heading phrased differently, a page the clustering could not resolve.

Measured against the deterministic parser on ITC and Asian Paints, this agreed
on 28 of 28 line items on each, including the Asian Paints page where the
balance sheet is printed beside the P&L. It is used as a fallback rather than
as the primary reader because on layouts the parser already handles it is free,
instant and reproducible, and this is none of those things.

Everything downstream is unchanged: the same concept mapping, the same
reconciliation checks. A figure from here is trusted no further than a figure
from there — both must still make the group subtotals add up.
"""
from __future__ import annotations

import re

from app.extract.statements import (ParsedStatement, LineItem, STATEMENT_HEADS,
                                    STATEMENT_END, TOTAL_RE, _years)
from app.llm.client import generate_json

# Content that identifies a statement page even when the heading is phrased
# unusually — the parser's heading regexes are exactly what fails on an
# unfamiliar filer, so page-finding cannot rely on them alone.
MARKERS = {
    "balance_sheet": (re.compile(r"total\s+equity\s+and\s+liabilit", re.I),
                      re.compile(r"total\s+assets", re.I)),
    "profit_loss": (re.compile(r"revenue\s+from\s+operations", re.I),
                    re.compile(r"total\s+(income|expenses)", re.I)),
}

GROUPS = ["Non-current assets", "Current assets", "Equity",
          "Non-current liabilities", "Current liabilities", "Income",
          "Expenses", "total", "other"]

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "current_period": {"type": "STRING"},
        "prior_period": {"type": "STRING"},
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "label": {"type": "STRING"},
                    "group": {"type": "STRING", "enum": GROUPS},
                    "current": {"type": "NUMBER", "nullable": True},
                    "prior": {"type": "NUMBER", "nullable": True},
                },
                "required": ["label", "group"],
            },
        },
    },
    "required": ["items"],
}

PROMPT = """Extract the {statement} from this page of an Indian annual report
prepared under Schedule III / Ind AS.

Rules:
- Take figures only from the {statement}. If another statement shares the page,
  ignore it entirely.
- Keep the printed label exactly; do not tidy or expand it.
- `group` is the heading the line sits under. Use "total" for printed totals
  such as TOTAL ASSETS.
- Figures in brackets are negative. Use null where a figure is absent.
- Do not calculate anything. Report only what is printed.
- current_period and prior_period as the financial year ending, e.g. "FY26".

PAGE
```
{page}
```"""

TITLES = {"balance_sheet": "Balance Sheet", "profit_loss": "Statement of Profit and Loss"}


def candidate_pages(pages: list[str], kind: str, limit: int = 4) -> list[int]:
    """Pages that look like this statement, best first.

    Scored on content rather than headings: two distinctive phrases plus a
    plausible number of figures, and at least two period years.
    """
    first, second = MARKERS[kind]
    scored: list[tuple[int, int]] = []
    for i, page in enumerate(pages):
        score = 0
        if first.search(page):
            score += 3
        if second.search(page):
            score += 2
        if STATEMENT_HEADS[kind].search(page):
            score += 2
        if len(_years(page[:6000])) >= 2:
            score += 1
        if score >= 4 and len(re.findall(r"\d[\d,]*\.?\d*", page)) > 40:
            scored.append((score, i))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [i for _score, i in scored[:limit]]


def _add_group_subtotals(result: ParsedStatement, page: int) -> None:
    """Sum each group from its components, as the deterministic parser does.

    Without these the balance-sheet identity check has nothing to reconcile
    and reports BLOCKED — so model output would be unverifiable, which is the
    one thing it must not be. The model is told not to calculate; the
    arithmetic stays on our side either way.
    """
    components: dict[str, list[tuple[float | None, float | None]]] = {}
    for item in result.items:
        if item.section and not TOTAL_RE.match(item.label):
            components.setdefault(item.section, []).append((item.current, item.prior))

    for name, rows in components.items():
        if len(rows) < 2:
            continue
        current = sum(v for v, _ in rows if v is not None)
        prior = sum(v for _, v in rows if v is not None)
        result.items.append(LineItem(
            label=f"Total {name.lower()}",
            current=round(current, 2) if current else None,
            prior=round(prior, 2) if prior else None,
            page=page, raw=f"computed: sum of {len(rows)} items under {name}",
            section=name, is_subtotal=True,
        ))


def parse_with_llm(pages: list[str], kind: str) -> ParsedStatement:
    """Best-effort statement extraction. Returns an empty result on failure."""
    result = ParsedStatement(kind=kind)
    for index in candidate_pages(pages, kind):
        page = pages[index]
        # Trim trailing signature blocks so they cannot be read as line items.
        cut = STATEMENT_END.search(page)
        body = page[:cut.start()] if cut else page

        try:
            data, _usage = generate_json(
                PROMPT.format(statement=TITLES[kind], page=body[:30000]),
                schema=SCHEMA)
        except Exception:
            continue

        items = data.get("items") if isinstance(data, dict) else data
        if not items:
            continue

        for row in items:
            label = str(row.get("label", "")).strip()
            current, prior = row.get("current"), row.get("prior")
            if len(label) < 3 or (current is None and prior is None):
                continue
            group = row.get("group")
            result.items.append(LineItem(
                label=label, current=current, prior=prior, page=index + 1,
                raw="read by model", section=None if group in ("total", "other") else group,
            ))

        if result.items:
            _add_group_subtotals(result, index + 1)
            result.current_year = data.get("current_period") if isinstance(data, dict) else None
            result.prior_year = data.get("prior_period") if isinstance(data, dict) else None
            if not result.current_year:
                found = _years(body[:8000])
                result.current_year = f"FY{found[0][2:]}" if found else None
                result.prior_year = f"FY{found[1][2:]}" if len(found) > 1 else None
            return result

    return result
