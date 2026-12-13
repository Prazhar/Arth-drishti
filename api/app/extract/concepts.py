"""Map a parsed line item onto a canonical concept id.

Labels vary between companies and between years ("amortization" vs
"amortisation", "Trade receivables" vs "Sundry debtors"), and the same label
means different things in different groups — "Investments" under Current assets
is not "Investments" under Non-current assets. So matching is done on the
normalised label *scoped by the group it sits in*.

First match wins, so put the specific patterns before the general ones.
"""
from __future__ import annotations

import re

from app.checks.rules import normalise

# group heading -> the prefix its concepts live under
SECTION_KEY = {
    "segment_revenue": "segment.revenue",
    "segment_result": "segment.result",
    "non-current assets": "assets.noncurrent",
    "noncurrent assets": "assets.noncurrent",
    "current assets": "assets.current",
    "equity": "equity",
    "non-current liabilities": "liabilities.noncurrent",
    "noncurrent liabilities": "liabilities.noncurrent",
    "current liabilities": "liabilities.current",
}

# (scope, label pattern, concept suffix) — scope None means "any group"
RULES: list[tuple[str | None, str, str]] = [
    # --- profit and loss -------------------------------------------------
    (None, r"^revenue_from_operations$",                 "pl.revenue"),
    # Some filers never print a single "Revenue from operations" line and give
    # only its components (Asian Paints splits products / services / other).
    # DERIVED below sums these into pl.revenue when the total is absent.
    (None, r"^revenue_from_sale_of_products$",           "pl.revenue_products"),
    (None, r"^revenue_from_sale_of_services$",           "pl.revenue_services"),
    (None, r"^other_operating_revenue$",                 "pl.revenue_other_operating"),
    (None, r"^other_income$",                            "pl.other_income"),
    (None, r"^total_income",                             "pl.total_income"),
    (None, r"^cost_of_materials_consumed$",              "pl.cost_materials"),
    (None, r"^purchases_of_stock_in_trade$",             "pl.purchases"),
    (None, r"changes_in_inventories",                    "pl.inventory_change"),
    (None, r"^excise_duty$",                             "pl.excise_duty"),
    (None, r"^employee_benefits?_expense",               "pl.employee_cost"),
    (None, r"^finance_costs?$",                          "pl.finance_costs"),
    (None, r"^depreciation_and_amorti[sz]ation",         "pl.depreciation"),
    (None, r"^other_expenses$",                          "pl.other_expenses"),
    (None, r"^total_expenses",                           "pl.total_expenses"),
    (None, r"^profit_before_exceptional",                "pl.pbt_before_exceptional"),
    (None, r"^exceptional_items",                        "pl.exceptional"),
    (None, r"^profit_before_tax",                        "pl.pbt"),
    (None, r"^current_tax$",                             "pl.tax_current"),
    (None, r"^deferred_tax$",                            "pl.tax_deferred"),
    (None, r"^profit_for_the_(year|period)",             "pl.pat"),

    # --- balance sheet totals -------------------------------------------
    # HUL suffixes its totals with the cross-reference, e.g.
    # "TOTAL EQUITY AND LIABILITIES [(A) + (B) + (C)]".
    (None, r"^total_assets(_|$)",                        "assets.total"),
    (None, r"^total_equity_and_liabilities(_|$)",        "liabilities_and_equity.total"),

    # --- non-current assets ---------------------------------------------
    ("assets.noncurrent", r"^property_plant",            "assets.noncurrent.ppe"),
    ("assets.noncurrent", r"^capital_work",              "assets.noncurrent.cwip"),
    ("assets.noncurrent", r"^investment_property",       "assets.noncurrent.investment_property"),
    ("assets.noncurrent", r"^goodwill",                  "assets.noncurrent.goodwill"),
    ("assets.noncurrent", r"intangible_assets_under",    "assets.noncurrent.intangibles_wip"),
    ("assets.noncurrent", r"intangible_assets",          "assets.noncurrent.intangibles"),
    ("assets.noncurrent", r"right_of_use|right_of_use_assets", "assets.noncurrent.rou"),
    ("assets.noncurrent", r"^investments$",              "assets.noncurrent.investments"),
    ("assets.noncurrent", r"^loans$",                    "assets.noncurrent.loans"),
    ("assets.noncurrent", r"^total(_-)?_?non",           "assets.noncurrent.total"),
    ("assets.noncurrent", r"^others?$|^other_financial", "assets.noncurrent.other_financial"),
    ("assets.noncurrent", r"^other",                     "assets.noncurrent.other"),

    # --- current assets ---------------------------------------------------
    ("assets.current", r"^inventories$",                 "assets.current.inventories"),
    ("assets.current", r"^investments$",                 "assets.current.investments"),
    ("assets.current", r"^trade_receivables|^sundry_debtors", "assets.current.trade_receivables"),
    ("assets.current", r"^cash_and_cash",                "assets.current.cash"),
    ("assets.current", r"bank_balance",                  "assets.current.bank_other"),
    ("assets.current", r"^loans$",                       "assets.current.loans"),
    ("assets.current", r"^total(_-)?_?current",          "assets.current.total"),
    ("assets.current", r"^others?$|^other_financial",    "assets.current.other_financial"),
    ("assets.current", r"^other",                        "assets.current.other"),

    # --- equity ------------------------------------------------------------
    ("equity", r"^equity_share_capital",                 "equity.share_capital"),
    ("equity", r"^other_equity",                         "equity.other"),
    ("equity", r"^total(_-)?_?equity",                   "equity.total"),

    # --- non-current liabilities ------------------------------------------
    ("liabilities.noncurrent", r"^borrowings$",          "liabilities.noncurrent.borrowings"),
    ("liabilities.noncurrent", r"^lease_liabilit",       "liabilities.noncurrent.lease"),
    ("liabilities.noncurrent", r"^provisions$",          "liabilities.noncurrent.provisions"),
    ("liabilities.noncurrent", r"^deferred_tax",         "liabilities.noncurrent.deferred_tax"),
    ("liabilities.noncurrent", r"^total(_-)?_?non",      "liabilities.noncurrent.total"),
    ("liabilities.noncurrent", r"^other",                "liabilities.noncurrent.other"),

    # --- current liabilities ----------------------------------------------
    ("liabilities.current", r"^borrowings$",             "liabilities.current.borrowings"),
    ("liabilities.current", r"^lease_liabilit",          "liabilities.current.lease"),
    ("liabilities.current", r"^trade_payables$",         "liabilities.current.trade_payables"),
    ("liabilities.current", r"other_than_micro",         "liabilities.current.trade_payables_other"),
    ("liabilities.current", r"micro.*small_enterprises|^and_small_enterprises",
                                                         "liabilities.current.trade_payables_msme"),
    ("liabilities.current", r"^provisions$",             "liabilities.current.provisions"),
    ("liabilities.current", r"^current_tax_liabilit",    "liabilities.current.tax"),
    ("liabilities.current", r"^total(_-)?_?current",     "liabilities.current.total"),
    ("liabilities.current", r"^other_financial",         "liabilities.current.other_financial"),
    ("liabilities.current", r"^other",                   "liabilities.current.other"),
]

_COMPILED = [(scope, re.compile(pat), concept) for scope, pat, concept in RULES]


def section_scope(section: str | None) -> str | None:
    if not section:
        return None
    return SECTION_KEY.get(section.strip().lower())


def concept_for(label: str, section: str | None,
                learned: dict[tuple[str, str | None], str] | None = None) -> str | None:
    """Canonical concept id for a line item, or None if we don't recognise it.

    `learned` holds reviewer-confirmed mappings for labels the rules miss; the
    rules still win, so a confirmed mapping can never override them.
    """
    key = normalise(label)
    scope = section_scope(section)
    # Segment names differ per company, so the segment itself becomes the id.
    if scope and scope.startswith("segment."):
        return f"{scope}.{key}"
    if key.startswith("printed_total") and scope:
        return f"printed.{scope}.total"
    for rule_scope, pattern, concept in _COMPILED:
        if rule_scope is not None and rule_scope != scope:
            continue
        if pattern.search(key):
            return concept
    if learned:
        return learned.get((key, section)) or learned.get((key, None))
    return None


# A demerger splits the P&L into continuing and discontinued columns, so the
# same concept legitimately appears more than once. The variant keeps them
# apart without fragmenting the concept id — a restatement check still compares
# like for like, and can say which basis each figure was reported on.
VARIANT_RE = [
    (re.compile(r"discontinued", re.I), "discontinued"),
    (re.compile(r"continuing", re.I), "continuing"),
]


def variant_for(label: str) -> str | None:
    for pattern, name in VARIANT_RE:
        if pattern.search(label):
            return name
    return None


# A total that can be rebuilt from its parts when a filer does not print it.
# Only used when the total itself was not extracted for that period and
# document, so a company reporting both is never double-counted.
DERIVED: list[tuple[str, list[str]]] = [
    ("pl.revenue", ["pl.revenue_products", "pl.revenue_services",
                    "pl.revenue_other_operating"]),
]
