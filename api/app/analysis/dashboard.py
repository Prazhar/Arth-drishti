"""Board-pack view: one verdict, a trend reading and a chart per area.

Mirrors the layout of `sample_board_dashboard.html` — each area gets a
verdict, the shape of its trend in words, and the positives and concerns that
follow from the numbers. Everything here is derived from the metrics engine
and the fact store, so each line still traces back to a page.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.analysis.metrics import _fy_sort

# How to read a movement in each measure. "up_bad" means a rise is a concern
# (inventory days), "up_good" means a rise is favourable (return on equity),
# "neutral" means the direction alone says nothing (the inventory balance
# itself rises with the business).
UP_GOOD, UP_BAD, NEUTRAL = "up_good", "up_bad", "neutral"

FACT, METRIC = "fact", "metric"


@dataclass
class Measure:
    concept: str
    label: str
    source: str = METRIC
    unit: str = ""
    direction: str = NEUTRAL
    chart: str | None = None      # "bar" | "line" | None


@dataclass
class Area:
    id: str
    title: str
    measures: list[Measure]
    section_id: str | None = None
    note: str | None = None


AREAS: list[Area] = [
    Area("revenue", "Revenue", [
        Measure("pl.revenue", "Revenue", FACT, " cr", UP_GOOD, "bar"),
        Measure("growth.revenue.yoy", "Revenue growth", METRIC, "%", NEUTRAL, "line"),
    ], section_id="is-revenue"),
    Area("materials", "Cost of materials", [
        Measure("pl.cost_materials", "Cost of materials consumed", FACT, " cr", NEUTRAL, "bar"),
        Measure("common_size.pl.cost_materials", "Materials as % of sales",
                METRIC, "%", UP_BAD, "line"),
    ], section_id="is-rm"),
    Area("employee", "Employee costs", [
        Measure("pl.employee_cost", "Employee cost", FACT, " cr", NEUTRAL, "bar"),
        Measure("common_size.pl.employee_cost", "As % of sales", METRIC, "%", UP_BAD, "line"),
    ], section_id="is-employee"),
    Area("other_expenses", "Other expenses", [
        Measure("pl.other_expenses", "Other expenses", FACT, " cr", NEUTRAL, "bar"),
        Measure("common_size.pl.other_expenses", "As % of sales", METRIC, "%", UP_BAD, "line"),
    ], section_id="is-sga"),
    Area("ebitda", "EBITDA", [
        Measure("ebitda", "EBITDA", METRIC, " cr", UP_GOOD, "bar"),
        Measure("margin.ebitda", "EBITDA margin", METRIC, "%", UP_GOOD, "line"),
    ], section_id="is-ebitda"),
    Area("finance", "Finance costs", [
        Measure("pl.finance_costs", "Finance costs", FACT, " cr", UP_BAD, "bar"),
        Measure("ratio.interest_cover", "Interest cover", METRIC, "x", UP_GOOD, "line"),
    ], section_id="is-finance"),
    Area("pat", "Profit after tax and tax expense", [
        Measure("pl.pat", "PAT", FACT, " cr", UP_GOOD, "bar"),
        Measure("margin.pat", "PAT margin", METRIC, "%", UP_GOOD, "line"),
        Measure("ratio.effective_tax", "Effective tax rate", METRIC, "%", NEUTRAL, "line"),
    ], section_id="is-tax"),
    Area("fixed_assets", "Fixed assets", [
        Measure("assets.noncurrent.ppe", "Property, plant and equipment",
                FACT, " cr", NEUTRAL, "bar"),
        # Capital work-in-progress is the capex pipeline: a rising balance
        # means spending that has not yet begun earning.
        Measure("assets.noncurrent.cwip", "Capital work-in-progress",
                FACT, " cr", NEUTRAL, "line"),
        Measure("assets.noncurrent.rou", "Right-of-use assets", FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-fa"),
    Area("inventory", "Inventory", [
        Measure("assets.current.inventories", "Inventory", FACT, " cr", NEUTRAL, "bar"),
        Measure("days.inventory", "Inventory days", METRIC, " days", UP_BAD, "line"),
    ], section_id="bs-inventories"),
    Area("receivables", "Trade receivables", [
        Measure("assets.current.trade_receivables", "Trade receivables",
                FACT, " cr", NEUTRAL, "bar"),
        Measure("days.receivables", "Debtor days", METRIC, " days", UP_BAD, "line"),
    ], section_id="bs-debtors"),
    Area("payables", "Trade payables", [
        Measure("days.payables", "Creditor days", METRIC, " days", NEUTRAL, "line"),
        # Dues to micro and small enterprises carry statutory payment terms,
        # so the split is a disclosure a reviewer asks about.
        Measure("liabilities.current.trade_payables_msme", "Dues to micro and small enterprises",
                FACT, " cr", NEUTRAL, "bar"),
        Measure("ratio.msme_payables", "MSME share of payables", METRIC, "%", NEUTRAL, "line"),
    ], section_id="bs-creditors"),
    Area("borrowings", "Borrowings and net debt", [
        Measure("debt.net", "Net debt", METRIC, " cr", UP_BAD, "bar"),
        Measure("ratio.debt_equity", "Debt to equity", METRIC, "x", UP_BAD, "line"),
        Measure("liabilities.current.borrowings", "Current borrowings",
                FACT, " cr", UP_BAD, "line"),
        Measure("liabilities.noncurrent.borrowings", "Non-current borrowings",
                FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-borrowings"),
    Area("returns", "Net worth and returns", [
        Measure("equity.total", "Net worth", FACT, " cr", UP_GOOD, "bar"),
        Measure("return.roe", "Return on equity", METRIC, "%", UP_GOOD, "line"),
        Measure("return.roce", "Return on capital employed", METRIC, "%", UP_GOOD, "line"),
    ], section_id="bs-networth"),
    Area("liquidity", "Liquidity", [
        Measure("ratio.current", "Current ratio", METRIC, "x", UP_GOOD, "line"),
        Measure("ratio.quick", "Quick ratio", METRIC, "x", UP_GOOD, "line"),
    ], section_id="afs-bs"),
    Area("depreciation", "Depreciation", [
        Measure("pl.depreciation", "Depreciation", FACT, " cr", NEUTRAL, "bar"),
        Measure("common_size.pl.depreciation", "As % of sales", METRIC, "%", UP_BAD, "line"),
    ], section_id="is-depreciation"),
    Area("equity", "Share capital and reserves", [
        Measure("equity.share_capital", "Share capital", FACT, " cr", NEUTRAL, "bar"),
        Measure("equity.other", "Other equity", FACT, " cr", UP_GOOD, "line"),
    ], section_id="bs-equity"),
    Area("intangibles", "Intangibles", [
        Measure("assets.noncurrent.intangibles", "Other intangible assets",
                FACT, " cr", NEUTRAL, "bar"),
        Measure("assets.noncurrent.goodwill", "Goodwill", FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-intangibles"),
    Area("investments", "Investments", [
        Measure("assets.noncurrent.investments", "Non-current investments",
                FACT, " cr", NEUTRAL, "bar"),
        Measure("assets.current.investments", "Current investments",
                FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-investments"),
    Area("loans", "Loans and advances", [
        Measure("assets.noncurrent.loans", "Non-current loans", FACT, " cr", NEUTRAL, "bar"),
        Measure("assets.current.loans", "Current loans", FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-loans"),
    Area("cash", "Cash and bank balances", [
        Measure("assets.current.cash", "Cash and cash equivalents",
                FACT, " cr", UP_GOOD, "bar"),
        Measure("assets.current.bank_other", "Other bank balances",
                FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-cash"),
    Area("securities", "Marketable securities", [
        Measure("assets.current.investments", "Current investments",
                FACT, " cr", NEUTRAL, "bar"),
    ], section_id="bs-securities"),
    Area("provisions", "Provisions", [
        Measure("liabilities.current.provisions", "Current provisions",
                FACT, " cr", NEUTRAL, "bar"),
        Measure("liabilities.noncurrent.provisions", "Non-current provisions",
                FACT, " cr", NEUTRAL, "line"),
    ], section_id="bs-provisions"),
    Area("cash_flow", "Cash flow", [], note="cash-flow-not-extracted"),
]

# Worst first, for the attention list and for rolling a group up to the worst
# of its children.
SEVERITY = {"Concern": 0, "Mixed": 1, "Review": 2,
            "No material change": 3, "Favourable": 4, "Not available": 5}

# A group node summarises the areas whose sections sit beneath it.
GROUPS = {"afs-is": "is-", "afs-bs": "bs-"}

KPIS = [
    ("pl.revenue", "Revenue", FACT, " cr", UP_GOOD),
    ("ebitda", "EBITDA", METRIC, " cr", UP_GOOD),
    ("pl.pat", "Profit after tax", FACT, " cr", UP_GOOD),
    ("debt.net", "Net debt", METRIC, " cr", UP_BAD),
    ("return.roe", "Return on equity", METRIC, "%", UP_GOOD),
    ("ratio.current", "Current ratio", METRIC, "x", UP_GOOD),
]

# Below these, a move is not worth remarking on.
FLAT = {"%": 0.5, " days": 2.0, "x": 0.05, " cr": None}   # None -> use 2% relative


def _series(index, concept: str) -> list[dict]:
    rows = index.get(concept, [])
    return sorted(rows, key=lambda r: _fy_sort(r["period"]))


def _shape(values: list[float]) -> str:
    diffs = [b - a for a, b in zip(values, values[1:])]
    if len(diffs) < 2:
        return "a single step"
    if all(d > 0 for d in diffs):
        return "rising every year"
    if all(d < 0 for d in diffs):
        return "falling every year"
    return "uneven, with rises and falls"


def _fmt(v: float, unit: str) -> str:
    if unit == "%":
        return f"{v:.1f}%"
    if unit == "x":
        return f"{v:.2f}x"
    if unit == " days":
        return f"{v:,.0f} days"
    return f"{v:,.0f}"


def _material(delta: float, first: float, unit: str) -> bool:
    threshold = FLAT.get(unit)
    if threshold is None:
        return abs(delta) > abs(first) * 0.02 if first else abs(delta) > 0
    return abs(delta) >= threshold


def _read(measure: Measure, rows: list[dict]) -> dict | None:
    """Turn one measure's series into a trend reading."""
    if len(rows) < 2:
        return None
    values = [r["value"] for r in rows]
    first, last = values[0], values[-1]
    delta = last - first
    pct = (delta / abs(first) * 100) if first else None
    years = len(values) - 1
    cagr = (((last / first) ** (1 / years) - 1) * 100
            if first > 0 and last > 0 and years else None)

    change = (f"{pct:+.1f}%" if pct is not None and measure.unit not in ("%", "x", " days")
              else f"{delta:+.1f} pts" if measure.unit == "%"
              else f"{delta:+,.0f} days" if measure.unit == " days"
              else f"{delta:+.2f}x")
    text = (f"{measure.label} moved from {_fmt(first, measure.unit)} in {rows[0]['period']} "
            f"to {_fmt(last, measure.unit)} in {rows[-1]['period']} ({change}); "
            f"the path is {_shape(values)}.")
    if cagr is not None and measure.unit == " cr":
        text += f" CAGR {cagr:.1f}%."

    material = _material(delta, first, measure.unit)
    verdict = "flat"
    if material and measure.direction != NEUTRAL:
        improving = (delta > 0) == (measure.direction == UP_GOOD)
        verdict = "good" if improving else "bad"

    return {
        "concept": measure.concept, "label": measure.label, "unit": measure.unit,
        "text": text, "verdict": verdict, "material": material,
        "first": first, "last": last, "delta": delta, "cagr": cagr,
        "periods": [r["period"] for r in rows], "values": values,
        "chart": measure.chart, "metric_ids": [r["id"] for r in rows],
    }


def build(facts, metrics) -> dict:
    index = {FACT: {}, METRIC: {}}
    for f in facts:
        if f.concept and f.value is not None and f.period and not f.concept.startswith("printed."):
            index[FACT].setdefault(f.concept, {}).setdefault(
                f.period, {"period": f.period, "value": f.value, "id": f.id})
    for m in metrics:
        if m.value is not None and m.period:
            index[METRIC].setdefault(m.concept, {})[m.period] = {
                "period": m.period, "value": m.value, "id": m.id}
    flat = {k: {c: list(v.values()) for c, v in d.items()} for k, d in index.items()}

    areas, counts = [], {"Favourable": 0, "Mixed": 0, "Concern": 0,
                         "Review": 0, "No material change": 0}
    for area in AREAS:
        readings = []
        for measure in area.measures:
            rows = _series(flat[measure.source], measure.concept)
            reading = _read(measure, rows)
            if reading:
                readings.append(reading)
        if not readings:
            areas.append({"id": area.id, "title": area.title, "section_id": area.section_id,
                          "verdict": "Not available", "readings": [],
                          "positives": [], "concerns": [], "note": area.note})
            continue

        good = sum(1 for r in readings if r["verdict"] == "good")
        bad = sum(1 for r in readings if r["verdict"] == "bad")
        moved = any(r["material"] for r in readings)
        verdict = ("Favourable" if good and not bad
                   else "Concern" if bad and not good
                   else "Mixed" if good and bad
                   else "Review" if moved
                   else "No material change")
        counts[verdict] = counts.get(verdict, 0) + 1
        areas.append({
            "id": area.id, "title": area.title, "section_id": area.section_id,
            "verdict": verdict, "readings": readings, "note": area.note,
            "positives": [r["text"] for r in readings if r["verdict"] == "good"],
            "concerns": [r["text"] for r in readings if r["verdict"] == "bad"],
        })

    kpis = []
    for concept, label, source, unit, direction in KPIS:
        rows = _series(flat[source], concept)
        if not rows:
            continue
        last = rows[-1]
        prior = rows[-2] if len(rows) > 1 else None
        delta = pct = None
        if prior and prior["value"]:
            delta = last["value"] - prior["value"]
            pct = delta / abs(prior["value"]) * 100
        good = None if delta is None else ((delta > 0) == (direction == UP_GOOD))
        kpis.append({
            "concept": concept, "label": label, "unit": unit,
            "period": last["period"], "value": last["value"],
            "display": _fmt(last["value"], unit),
            "delta": delta, "delta_pct": pct, "prior_period": prior["period"] if prior else None,
            "good": good,
        })

    headline = [a for a in areas if a["id"] in ("revenue", "ebitda", "pat")]
    summary = " ".join(r["text"] for a in headline for r in a["readings"][:1])

    by_section = {a["section_id"]: a for a in areas if a["section_id"]}

    # --- group nodes summarise the areas beneath them ---------------------
    for group_id, prefix in GROUPS.items():
        children = [a for a in areas
                    if a["section_id"] and a["section_id"].startswith(prefix)
                    and a["verdict"] != "Not available"]
        if not children:
            continue
        worst = min((c["verdict"] for c in children), key=lambda v: SEVERITY[v])
        rolled_up = {
            "positives": [f"{c['title']}: {t}" for c in children for t in c["positives"]],
            "concerns": [f"{c['title']}: {t}" for c in children for t in c["concerns"]],
        }
        own = by_section.get(group_id)
        if own:
            # afs-bs already carries liquidity; keep its charts and take the
            # worse of its own verdict and its children's.
            own["verdict"] = min((own["verdict"], worst), key=lambda v: SEVERITY[v])
            own["positives"] = own["positives"] + rolled_up["positives"]
            own["concerns"] = own["concerns"] + rolled_up["concerns"]
            own["rollup_of"] = len(children)
        else:
            by_section[group_id] = {
                "id": group_id, "title": group_id, "section_id": group_id,
                "verdict": worst, "readings": [], "note": None,
                "rollup_of": len(children), **rolled_up,
            }

    # --- the Company Analysis sections aggregate everything ---------------
    graded = [a for a in areas if a["verdict"] != "Not available"]
    aggregates = {
        "ca-positives": ("Key positives", "positives", graded),
        "ca-negatives": ("Key negatives", "concerns", graded),
        "ca-risks": ("Key risks", "concerns",
                     [a for a in graded if a["verdict"] == "Concern"]),
    }
    for section_id, (title, field, source) in aggregates.items():
        lines = [f"{a['title']}: {t}" for a in source for t in a[field]]
        if not lines:
            continue
        by_section[section_id] = {
            "id": section_id, "title": title, "section_id": section_id,
            "verdict": "Favourable" if field == "positives" else "Concern",
            "readings": [], "note": None,
            "positives": lines if field == "positives" else [],
            "concerns": [] if field == "positives" else lines,
        }

    # The group merge above can worsen an area's verdict in place, so the
    # tallies have to be taken after it, not during the first pass.
    counts = {k: 0 for k in counts}
    for a in areas:
        if a["verdict"] in counts:
            counts[a["verdict"]] += 1

    attention = sorted(
        (a for a in areas if a["verdict"] in ("Concern", "Mixed", "Review")),
        key=lambda a: (SEVERITY[a["verdict"]], a["title"]))

    return {"counts": counts, "summary": summary, "kpis": kpis, "areas": areas,
            "by_section": by_section, "attention": attention,
            "unavailable": [a["title"] for a in areas if a["verdict"] == "Not available"]}
