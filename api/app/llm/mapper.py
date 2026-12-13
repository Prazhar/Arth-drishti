"""Propose a concept for labels the deterministic rules did not recognise.

The rules in `concepts.py` cover the Schedule III captions, which is most of
what Indian filers print. What they cannot cover is every synonym every company
invents — "Sundry debtors" for trade receivables, "Stock-in-hand" for
inventories. That tail is what this is for.

Two safeguards, both already in place:

  * the model only ever chooses from the existing concept vocabulary, or
    answers null — it cannot invent a concept
  * a mis-mapped balance sheet line stops the group subtotals adding up to the
    printed total, and `check_balance_sheet_identity` fails loudly
"""
from __future__ import annotations

from app.extract.concepts import RULES
from app.llm.client import generate_json

VOCABULARY = sorted({concept for _scope, _pattern, concept in RULES})

PROMPT = """You are mapping line items from an Indian company's financial statements
onto a fixed vocabulary of concept ids.

Rules:
- Choose a concept id from the list, or null if none genuinely fits.
- The "group" tells you where the line sits in the statement. A line under
  "Current assets" must map to an assets.current.* concept, and so on.
- Never invent a concept id that is not in the list.
- Prefer null over a loose match. A wrong mapping corrupts the figures.

Concept vocabulary:
{vocabulary}

Lines to map:
{lines}

Return JSON only, as a list of objects with keys "n", "concept":
[{{"n": 1, "concept": "assets.current.inventories"}}, ...]
"""


def propose(items: list[tuple[str, str | None]], *, batch_size: int = 40) -> dict:
    """items is a list of (label, group). Returns {(label, group): concept}."""
    out: dict[tuple[str, str | None], str] = {}
    usage_total = {"promptTokenCount": 0, "candidatesTokenCount": 0}

    for start in range(0, len(items), batch_size):
        batch = items[start:start + batch_size]
        lines = "\n".join(
            f'{i + 1}. "{label}"' + (f' [group: {group}]' if group else "")
            for i, (label, group) in enumerate(batch))
        proposals, usage = generate_json(
            PROMPT.format(vocabulary="\n".join(VOCABULARY), lines=lines))

        for row in proposals if isinstance(proposals, list) else []:
            try:
                index = int(row["n"]) - 1
            except (KeyError, TypeError, ValueError):
                continue
            concept = row.get("concept")
            # Anything outside the vocabulary is discarded, not trusted.
            if 0 <= index < len(batch) and concept in VOCABULARY:
                out[batch[index]] = concept
        for k in usage_total:
            usage_total[k] += usage.get(k, 0)

    return {"mappings": out, "usage": usage_total}
