"""Turn computed metrics into the sentences a due diligence report actually uses.

No model is involved. The reference reports' analysis is formulaic —

    "Adjusted net profit has grown at a two-year CAGR of 131% to Rs 31 mn in
     FY14 from Rs 6 mn in FY12."
    "Its raw material cost as a percentage of sales reduced from 97% in FY12
     to 86% in FY13."
    "Momai's inventory days have increased to 128 in FY14 from 11 in FY12."

— so each is a template over values we already hold. Every sentence carries the
metric and fact ids behind it; a sentence that cannot cite is not emitted.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.analysis.metrics import _fy_sort

# A move smaller than this is not worth a sentence.
MATERIAL_PCT = 0.5      # percentage points
MATERIAL_DAYS = 2.0     # days
MATERIAL_RATIO = 0.05   # turns


@dataclass
class Sentence:
    section_id: str
    text: str
    metric_ids: list[str] = field(default_factory=list)
    fact_ids: list[str] = field(default_factory=list)


def money(v: float) -> str:
    return f"Rs {v:,.0f} cr" if abs(v) >= 100 else f"Rs {v:,.2f} cr"


def pct(v: float) -> str:
    return f"{v:.1f}%"


def _dir(delta: float, up: str, down: str) -> str:
    return up if delta > 0 else down


class MetricIndex:
    def __init__(self, metrics):
        self._by: dict[tuple[str, str], object] = {}
        self.periods: set[str] = set()
        for m in metrics:
            if m.value is None or not m.period:
                continue
            self._by[(m.concept, m.period)] = m
            self.periods.add(m.period)

    def get(self, concept: str, period: str):
        return self._by.get((concept, period))

    def series(self, concept: str) -> list:
        rows = [m for (c, _p), m in self._by.items() if c == concept]
        return sorted(rows, key=lambda m: _fy_sort(m.period))

    def sorted_periods(self) -> list[str]:
        return sorted(self.periods, key=_fy_sort)


# --- sentence families -----------------------------------------------------

def _cagr(idx: MetricIndex, section: str, concept: str, label: str) -> list[Sentence]:
    """"X grew at an n-year CAGR of y% to A in FYb from B in FYa." """
    cagr = idx.series(f"growth.{concept}.cagr")
    if not cagr:
        return []
    m = cagr[-1]
    verb = _dir(m.value, "grew", "declined")
    years = m.formula.split("-year")[0].strip() if "-year" in m.formula else ""
    span = m.formula.split(",")[-1].strip() if "," in m.formula else ""
    return [Sentence(section,
                     f"{label} {verb} at a {years}-year CAGR of {pct(abs(m.value))} "
                     f"({span}).", [m.id], list(m.inputs or []))]


def _margin(idx: MetricIndex, section: str, concept: str, label: str) -> list[Sentence]:
    """"X margin expanded n bps to b% in FYb from a% in FYa." """
    rows = idx.series(concept)
    if len(rows) < 2:
        return []
    a, b = rows[-2], rows[-1]
    delta = b.value - a.value
    if abs(delta) < MATERIAL_PCT:
        return [Sentence(section,
                         f"{label} was broadly flat at {pct(b.value)} in {b.period} "
                         f"({pct(a.value)} in {a.period}).",
                         [a.id, b.id], list(b.inputs or []))]
    return [Sentence(section,
                     f"{label} {_dir(delta, 'expanded', 'contracted')} "
                     f"{abs(delta) * 100:,.0f} bps to {pct(b.value)} in {b.period} "
                     f"from {pct(a.value)} in {a.period}.",
                     [a.id, b.id], list(b.inputs or []))]


def _days(idx: MetricIndex, section: str, concept: str, label: str) -> list[Sentence]:
    rows = idx.series(concept)
    if len(rows) < 2:
        return []
    a, b = rows[0], rows[-1]
    delta = b.value - a.value
    if abs(delta) < MATERIAL_DAYS:
        return [Sentence(section,
                         f"{label} were broadly stable at {b.value:,.0f} in {b.period} "
                         f"({a.value:,.0f} in {a.period}).",
                         [a.id, b.id], list(b.inputs or []))]
    return [Sentence(section,
                     f"{label} {_dir(delta, 'increased', 'reduced')} to "
                     f"{b.value:,.0f} in {b.period} from {a.value:,.0f} in {a.period}.",
                     [a.id, b.id], list(b.inputs or []))]


def _unit(m) -> tuple:
    """Formatter and materiality threshold for a metric's own unit."""
    if m.unit == "%":
        return (lambda v: pct(v)), MATERIAL_PCT
    if m.unit == "days":
        return (lambda v: f"{v:,.0f} days"), MATERIAL_DAYS
    return (lambda v: f"{v:,.2f}x"), MATERIAL_RATIO


def _ratio(idx: MetricIndex, section: str, concept: str, label: str) -> list[Sentence]:
    rows = idx.series(concept)
    if not rows:
        return []
    b = rows[-1]
    show, threshold = _unit(b)
    if len(rows) < 2 or abs(b.value - rows[0].value) < threshold:
        return [Sentence(section, f"{label} stood at {show(b.value)} in {b.period}.",
                         [b.id], list(b.inputs or []))]
    a = rows[0]
    return [Sentence(section,
                     f"{label} {_dir(b.value - a.value, 'improved', 'weakened')} to "
                     f"{show(b.value)} in {b.period} from {show(a.value)} in {a.period}.",
                     [a.id, b.id], list(b.inputs or []))]


def _net_debt(idx: MetricIndex, section: str, concept: str, label: str) -> list[Sentence]:
    """Negative net debt is net cash, and saying "net debt of -19,811" is the
    kind of sentence a reader has to stop and decode."""
    rows = idx.series(concept)
    if not rows:
        return []
    m = rows[-1]
    position = "net cash" if m.value < 0 else "net debt"
    return [Sentence(section,
                     f"The company was in a {position} position of "
                     f"{money(abs(m.value))} as at {m.period}.",
                     [m.id], list(m.inputs or []))]


def _common_size(idx: MetricIndex, section: str, concept: str, label: str) -> list[Sentence]:
    rows = idx.series(f"common_size.{concept}")
    if len(rows) < 2:
        return []
    a, b = rows[0], rows[-1]
    if abs(b.value - a.value) < MATERIAL_PCT:
        return [Sentence(section,
                         f"{label} held at {pct(b.value)} of sales in {b.period}.",
                         [b.id], list(b.inputs or []))]
    return [Sentence(section,
                     f"{label} as a percentage of sales "
                     f"{_dir(b.value - a.value, 'rose', 'reduced')} from {pct(a.value)} "
                     f"in {a.period} to {pct(b.value)} in {b.period}.",
                     [a.id, b.id], list(b.inputs or []))]


# section_id -> the sentences it gets
PLAN = [
    ("ca-financials", _cagr, "revenue", "Revenue from operations"),
    ("ca-financials", _margin, "margin.ebitda", "EBITDA margin"),
    ("ca-financials", _margin, "margin.pat", "PAT margin"),
    ("is-revenue", _cagr, "revenue", "Revenue from operations"),
    ("is-ebitda", _margin, "margin.ebitda", "EBITDA margin"),
    ("is-tax", _margin, "margin.pbt", "PBT margin"),
    ("is-rm", _common_size, "pl.cost_materials", "Raw material cost"),
    ("is-employee", _common_size, "pl.employee_cost", "Employee cost"),
    ("is-depreciation", _common_size, "pl.depreciation", "Depreciation"),
    ("is-finance", _common_size, "pl.finance_costs", "Finance costs"),
    ("is-finance", _ratio, "ratio.interest_cover", "Interest cover"),
    ("bs-inventories", _days, "days.inventory", "Inventory days"),
    ("bs-debtors", _days, "days.receivables", "Debtor days"),
    ("bs-creditors", _days, "days.payables", "Creditor days"),
    ("bs-borrowings", _ratio, "ratio.debt_equity", "Debt to equity"),
    ("bs-networth", _ratio, "return.roe", "Return on equity"),
]

LEVELS = [
    ("bs-cash", "debt.net", "Net cash position"),
]


def generate(metrics, exceptions=None, facts=None) -> list[Sentence]:
    idx = MetricIndex(metrics)
    # Segment names are whatever the company calls them, so take the label
    # straight off the fact rather than reconstructing it from the concept id.
    names = {}
    for f in (facts or []):
        if f.concept and f.concept.startswith("segment.revenue."):
            names.setdefault(f.concept[len("segment.revenue."):], f.key)
    out: list[Sentence] = []

    for section, fn, concept, label in PLAN:
        out.extend(fn(idx, section, concept, label))
    for section, concept, label in LEVELS:
        out.extend(_net_debt(idx, section, concept, label))

    # Working capital is the headline of both reference reports, so it gets a
    # joined-up sentence rather than three separate ones.
    ccc = idx.series("days.cash_conversion")
    if len(ccc) >= 2:
        a, b = ccc[0], ccc[-1]
        if abs(b.value - a.value) >= MATERIAL_DAYS:
            out.append(Sentence(
                "ca-negatives" if b.value > a.value else "ca-positives",
                f"The cash conversion cycle {_dir(b.value - a.value, 'lengthened', 'shortened')} "
                f"to {b.value:,.0f} days in {b.period} from {a.value:,.0f} days in {a.period}.",
                [a.id, b.id], list(b.inputs or [])))

    # Revenue mix by business segment.
    shares = [(c[len("share."):], m) for (c, _p), m in idx._by.items()
              if c.startswith("share.") and m.period == (idx.sorted_periods() or [None])[-1]]
    if shares:
        shares.sort(key=lambda t: -t[1].value)
        def name(k):
            return names.get(k, k.replace("_", " "))
        top = shares[0]
        rest = ", ".join(f"{name(k)} {pct(m.value)}" for k, m in shares[1:4])
        out.append(Sentence(
            "co-products",
            f"{name(top[0])} is the largest segment at {pct(top[1].value)} of revenue "
            f"in {top[1].period}" + (f", followed by {rest}." if rest else "."),
            [m.id for _k, m in shares], []))
        margins = [(k, idx.get(f"segment_margin.{k}", top[1].period)) for k, _m in shares]
        margins = [(k, m) for k, m in margins if m is not None]
        if margins:
            best = max(margins, key=lambda t: t[1].value)
            out.append(Sentence(
                "co-products",
                f"{name(best[0])} earns the highest segment margin at "
                f"{pct(best[1].value)} in {best[1].period}.",
                [best[1].id], list(best[1].inputs or [])))

    # Unresolved checks are findings in their own right.
    for x in (exceptions or []):
        if x.status == "open" and x.severity == "high":
            out.append(Sentence("es-findings", x.title, [], list(x.fact_ids or [])))
    return out
