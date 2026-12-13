"""Derive financial metrics from the fact store.

Every metric records the fact ids it was computed from and the formula used, so
a figure in the report can always be traced back through the metric to the
printed page it came from. Pure Python — no pandas in the venv, and none needed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

DAYS = 365.0


@dataclass
class Derived:
    concept: str
    period: str | None
    value: float | None
    unit: str
    inputs: list[str] = field(default_factory=list)
    formula: str = ""


class FactIndex:
    """Lookup of concept -> period -> the fact we should use.

    Two facts can describe the same concept and period: one from the year's own
    accounts and one restated as a comparative in a later report. The later
    report wins, because that is the basis the company now reports on.
    """

    def __init__(self, facts):
        self._by: dict[tuple[str, str], object] = {}
        self.periods: set[str] = set()
        order = {d: i for i, d in enumerate(
            sorted({f.document_id for f in facts if f.document_id}))}

        for f in facts:
            if not f.concept or f.period is None or f.value is None:
                continue
            if f.concept.startswith("printed."):
                continue
            self.periods.add(f.period)
            key = (f.concept, f.period)
            held = self._by.get(key)
            if held is None or _precedence(f, order) > _precedence(held, order):
                self._by[key] = f

    def fact(self, concept: str, period: str):
        return self._by.get((concept, period))

    def get(self, concept: str, period: str) -> float | None:
        f = self.fact(concept, period)
        return None if f is None else f.value

    def sum(self, concepts: list[str], period: str) -> tuple[float | None, list[str]]:
        total, ids = 0.0, []
        for c in concepts:
            f = self.fact(c, period)
            if f is not None:
                total += f.value
                ids.append(f.id)
        return (total if ids else None, ids)

    def sorted_periods(self) -> list[str]:
        return sorted(self.periods, key=_fy_sort)


def _precedence(f, order: dict) -> tuple:
    """Prefer the later document, then the continuing-operations figure.

    Where a demerger splits the P&L, revenue is reported on a continuing basis,
    so pairing it with a total-operations profit overstates every margin — ITC
    FY25 reads as a 47% PAT margin that way, because the total includes a
    one-off gain on the Hotels demerger. Continuing is the comparable basis.
    """
    variant_rank = {"continuing": 2, None: 1, "discontinued": 0}
    return (order.get(f.document_id, -1), variant_rank.get(f.variant, 0))


def _fy_sort(period: str) -> tuple:
    digits = "".join(ch for ch in period if ch.isdigit())
    return (0, int(digits)) if digits else (1, 0)


def _div(a: float | None, b: float | None) -> float | None:
    if a is None or b in (None, 0):
        return None
    return a / b


# --- the metric definitions ------------------------------------------------

COGS = ["pl.cost_materials", "pl.purchases", "pl.inventory_change"]
PAYABLES = ["liabilities.current.trade_payables_msme",
            "liabilities.current.trade_payables_other",
            "liabilities.current.trade_payables"]
BORROWINGS = ["liabilities.current.borrowings", "liabilities.noncurrent.borrowings"]
LIQUID = ["assets.current.cash", "assets.current.bank_other", "assets.current.investments"]


def compute(facts) -> list[Derived]:
    idx = FactIndex(facts)
    out: list[Derived] = []
    periods = idx.sorted_periods()

    def add(concept, period, value, unit, ids, formula):
        if value is not None:
            out.append(Derived(concept, period, round(value, 2), unit, ids, formula))

    for p in periods:
        revenue = idx.get("pl.revenue", p)
        pbt = idx.get("pl.pbt", p)
        fin = idx.get("pl.finance_costs", p)
        dep = idx.get("pl.depreciation", p)
        oth = idx.get("pl.other_income", p)
        pat = idx.get("pl.pat", p)

        fid = lambda c: ([idx.fact(c, p).id] if idx.fact(c, p) else [])

        # --- earnings aggregates -------------------------------------------
        ebit = ebitda = None
        if pbt is not None and fin is not None:
            ebit = pbt + fin - (oth or 0)
            add("ebit", p, ebit, "INR_crore", fid("pl.pbt") + fid("pl.finance_costs")
                + fid("pl.other_income"), "PBT + finance costs - other income")
            if dep is not None:
                ebitda = ebit + dep
                add("ebitda", p, ebitda, "INR_crore",
                    fid("pl.pbt") + fid("pl.finance_costs") + fid("pl.depreciation")
                    + fid("pl.other_income"),
                    "PBT + finance costs + depreciation - other income")

        # --- margins ---------------------------------------------------------
        for name, num, num_ids, label in (
            ("margin.ebitda", ebitda, fid("pl.pbt") + fid("pl.finance_costs") + fid("pl.depreciation"), "EBITDA"),
            ("margin.pbt", pbt, fid("pl.pbt"), "PBT"),
            ("margin.pat", pat, fid("pl.pat"), "PAT"),
        ):
            v = _div(num, revenue)
            add(name, p, v * 100 if v is not None else None, "%",
                num_ids + fid("pl.revenue"), f"{label} / revenue")

        # --- working capital -------------------------------------------------
        cogs, cogs_ids = idx.sum(COGS, p)
        inv = idx.get("assets.current.inventories", p)
        rec = idx.get("assets.current.trade_receivables", p)
        pay, pay_ids = idx.sum(PAYABLES, p)

        d_inv = _div(inv, cogs)
        add("days.inventory", p, d_inv * DAYS if d_inv else None, "days",
            fid("assets.current.inventories") + cogs_ids, "inventory / COGS x 365")
        d_rec = _div(rec, revenue)
        add("days.receivables", p, d_rec * DAYS if d_rec else None, "days",
            fid("assets.current.trade_receivables") + fid("pl.revenue"),
            "trade receivables / revenue x 365")
        d_pay = _div(pay, cogs)
        add("days.payables", p, d_pay * DAYS if d_pay else None, "days",
            pay_ids + cogs_ids, "trade payables / COGS x 365")
        if None not in (d_inv, d_rec, d_pay):
            add("days.cash_conversion", p, (d_inv + d_rec - d_pay) * DAYS, "days",
                fid("assets.current.inventories") + fid("assets.current.trade_receivables")
                + pay_ids + cogs_ids + fid("pl.revenue"),
                "inventory days + receivable days - payable days")

        # --- liquidity --------------------------------------------------------
        ca = idx.get("assets.current.total", p)
        cl = idx.get("liabilities.current.total", p)
        add("ratio.current", p, _div(ca, cl), "x",
            fid("assets.current.total") + fid("liabilities.current.total"),
            "current assets / current liabilities")
        if ca is not None and inv is not None:
            add("ratio.quick", p, _div(ca - inv, cl), "x",
                fid("assets.current.total") + fid("assets.current.inventories")
                + fid("liabilities.current.total"),
                "(current assets - inventories) / current liabilities")

        # --- leverage ---------------------------------------------------------
        debt, debt_ids = idx.sum(BORROWINGS, p)
        liquid, liquid_ids = idx.sum(LIQUID, p)
        equity = idx.get("equity.total", p)
        add("debt.total", p, debt, "INR_crore", debt_ids, " + ".join(BORROWINGS))
        if debt is not None and liquid is not None:
            add("debt.net", p, debt - liquid, "INR_crore", debt_ids + liquid_ids,
                "total borrowings - cash, bank balances and current investments")
        add("ratio.debt_equity", p, _div(debt, equity), "x",
            debt_ids + fid("equity.total"), "total borrowings / total equity")
        add("ratio.interest_cover", p, _div(ebit, fin), "x",
            fid("pl.pbt") + fid("pl.finance_costs"), "EBIT / finance costs")

        # --- returns ----------------------------------------------------------
        if equity is not None and debt is not None and ebit is not None:
            add("return.roce", p, _div(ebit, equity + debt) * 100
                if _div(ebit, equity + debt) is not None else None, "%",
                fid("equity.total") + debt_ids, "EBIT / (equity + debt)")
        roe = _div(pat, equity)
        add("return.roe", p, roe * 100 if roe is not None else None, "%",
            fid("pl.pat") + fid("equity.total"), "PAT / total equity")

        # --- tax and payables detail ----------------------------------------
        tax_total, tax_ids = idx.sum(["pl.tax_current", "pl.tax_deferred"], p)
        add("ratio.effective_tax", p,
            (_div(tax_total, pbt) or 0) * 100 if _div(tax_total, pbt) is not None else None,
            "%", tax_ids + fid("pl.pbt"), "(current + deferred tax) / PBT")

        msme = idx.get("liabilities.current.trade_payables_msme", p)
        payables_total, payables_ids = idx.sum(PAYABLES, p)
        share = _div(msme, payables_total)
        add("ratio.msme_payables", p, share * 100 if share is not None else None, "%",
            fid("liabilities.current.trade_payables_msme") + payables_ids,
            "dues to micro and small enterprises / total trade payables")

        # --- common size ------------------------------------------------------
        for concept in ("pl.cost_materials", "pl.employee_cost", "pl.other_expenses",
                        "pl.depreciation", "pl.finance_costs", "pl.excise_duty"):
            v = _div(idx.get(concept, p), revenue)
            add(f"common_size.{concept}", p, v * 100 if v is not None else None, "%",
                fid(concept) + fid("pl.revenue"), f"{concept} / revenue")

    # --- segment mix ---------------------------------------------------------
    seg_revenue = sorted({c for (c, _p) in idx._by if c.startswith("segment.revenue.")})
    for p in periods:
        total = sum(v for c in seg_revenue if (v := idx.get(c, p)) is not None)
        for c in seg_revenue:
            v = idx.get(c, p)
            if v is None or not total:
                continue
            f = idx.fact(c, p)
            add(f"share.{c[len('segment.revenue.'):]}", p, v / total * 100, "%",
                [f.id] if f else [], f"{c} / total segment revenue")
            result_fact = idx.fact(c.replace(".revenue.", ".result."), p)
            if result_fact and v:
                add(f"segment_margin.{c[len('segment.revenue.'):]}", p,
                    result_fact.value / v * 100, "%",
                    [f.id, result_fact.id] if f else [result_fact.id],
                    "segment result / segment revenue")

    # --- growth, across periods ---------------------------------------------
    for concept, name in (("pl.revenue", "revenue"), ("pl.pat", "pat"),
                          ("assets.total", "assets")):
        series = [(p, idx.get(concept, p)) for p in periods]
        series = [(p, v) for p, v in series if v is not None]
        for (p0, v0), (p1, v1) in zip(series, series[1:]):
            if v0:
                f0, f1 = idx.fact(concept, p0), idx.fact(concept, p1)
                add(f"growth.{name}.yoy", p1, (v1 - v0) / abs(v0) * 100, "%",
                    [f.id for f in (f0, f1) if f], f"{name} change on {p0}")
        if len(series) >= 2:
            (p0, v0), (p1, v1) = series[0], series[-1]
            years = len(series) - 1
            if v0 > 0 and v1 > 0:
                add(f"growth.{name}.cagr", p1, ((v1 / v0) ** (1 / years) - 1) * 100, "%",
                    [f.id for f in (idx.fact(concept, p0), idx.fact(concept, p1)) if f],
                    f"{years}-year CAGR, {p0} to {p1}")
    return out
