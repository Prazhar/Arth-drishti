"""Static catalogue: the data sources we accept and the report's section tree.

The section tree mirrors the CRISIL "Company Analysis and Financial Due
Diligence" format (see MOMAI_FDD.pdf). The backend owns this so the UI and the
report generator cannot drift apart.

`needs` lists the sources a section can be auto-populated from. An empty
`needs` means the section is narrative and has to be written by hand.
"""

SOURCES = [
    {"id": "mca", "title": "Import from MCA", "short": "MCA",
     "subtitle": "AOC-4, MGT-7, charges, directors",
     "unlocks": "Directors, shareholding, charges, group structure",
     "available": True, "kind": "fetch"},
    {"id": "fs", "title": "Audited financials / forecast", "short": "Audited financials",
     "subtitle": "PDF or XLSX/CSV",
     "unlocks": "Income statement, balance sheet, ratios",
     "available": True, "kind": "upload", "accept": ".pdf,.xlsx,.xls,.csv"},
    {"id": "ledger", "title": "Upload Excel or CSV", "short": "Trial balance / ledgers",
     "subtitle": "Trial balance, ledgers, MIS",
     "unlocks": "Expense detail, related-party testing",
     "available": True, "kind": "upload", "accept": ".xlsx,.xls,.csv"},
    {"id": "tally", "title": "Import from Tally", "short": "Tally",
     "subtitle": "Books of accounts export",
     "unlocks": "Journal-level testing, cut-off checks",
     "available": False, "kind": "fetch"},
    {"id": "gst", "title": "GST returns", "short": "GST returns",
     "subtitle": "GSTR-1, GSTR-3B, GSTR-2B",
     "unlocks": "Revenue reconciliation",
     "available": False, "kind": "fetch"},
    {"id": "bank", "title": "Bank statements", "short": "Bank statements",
     "subtitle": "PDF, Excel or CSV",
     "unlocks": "Cash verification, debt servicing",
     "available": False, "kind": "upload", "accept": ".pdf,.xlsx,.xls,.csv"},
    {"id": "tax", "title": "Income tax data", "short": "ITR / 26AS",
     "subtitle": "ITR, Form 26AS, AIS",
     "unlocks": "Tax reconciliation",
     "available": False, "kind": "fetch"},
    {"id": "other", "title": "Other documents", "short": "Other documents",
     "subtitle": "Any other file — agreements, registers, notes",
     "unlocks": "Supporting evidence, classified on review",
     "available": True, "kind": "upload",
     "anyType": True, "requiresDescription": True},
]

SOURCE_IDS = {s["id"] for s in SOURCES}
REQUIRE_DESCRIPTION = {s["id"] for s in SOURCES if s.get("requiresDescription")}

INDUSTRIES = [
    "Textiles & Apparel", "Specialty Chemicals", "Pharmaceuticals",
    "Information Technology", "Financial Services", "Engineering & Capital Goods",
    "FMCG", "Automotive & Components", "Real Estate & Construction",
    "Logistics", "Healthcare", "Other",
]


def _leaf(sid, title, needs, **kw):
    return {"id": sid, "title": title, "needs": needs, **kw}


SECTIONS = [
    {"id": "company-analysis", "number": "1", "title": "Company Analysis", "page": 6,
     "children": [
         _leaf("ca-background", "Company background", ["fs", "mca"]),
         _leaf("ca-positives", "Key positives", ["fs"]),
         _leaf("ca-negatives", "Key negatives", ["fs"]),
         _leaf("ca-risks", "Key risks", ["fs"]),
         _leaf("ca-governance", "Management and corporate governance", ["fs", "mca"]),
         _leaf("ca-financials", "Key financials", ["fs"]),
     ]},
    {"id": "fdd", "number": "2", "title": "Financial Due Diligence", "page": 9,
     "children": [
         {"id": "fdd-overview", "title": "Company Overview", "children": [
             _leaf("co-business", "Business overview", ["fs"]),
             _leaf("co-products", "Products", ["fs"]),
             _leaf("co-board", "Board of directors", ["fs", "mca"]),
         ]},
     ]},
    {"id": "exec-summary", "number": "3", "title": "Executive Summary", "page": 12,
     "children": [
         _leaf("es-findings", "Key Findings", ["fs", "mca"]),
     ]},
    {"id": "afs", "number": "4", "title": "Analysis of Financial Statements", "page": 15,
     "children": [
         {"id": "afs-is", "title": "Income Statement Analysis", "page": 15, "children": [
             _leaf("is-revenue", "Revenue analysis", ["fs"]),
             _leaf("is-customers", "Top customers", ["ledger"]),
             _leaf("is-seasonality", "Seasonality of revenues", ["ledger"]),
             _leaf("is-rm", "Raw material cost", ["fs"]),
             _leaf("is-power", "Power and fuel cost", ["fs"]),
             _leaf("is-mfg", "Manufacturing expenses", ["fs"]),
             _leaf("is-employee", "Employee cost", ["fs"]),
             _leaf("is-promoter", "Remuneration of promoter", ["fs", "mca"]),
             _leaf("is-sga", "Selling, general and administrative expenses", ["fs"]),
             _leaf("is-ebitda", "Analysis of EBITDA margin", ["fs"]),
             _leaf("is-finance", "Finance charges", ["fs"]),
             _leaf("is-depreciation", "Depreciation", ["fs"]),
             _leaf("is-tax", "Tax rate and net income", ["fs"]),
         ]},
         {"id": "afs-bs", "title": "Balance Sheet Analysis", "page": 22, "children": [
             _leaf("bs-equity", "Equity share capital", ["fs"]),
             _leaf("bs-networth", "Net worth", ["fs"]),
             _leaf("bs-buildup", "Build-up of equity share capital", ["mca"]),
             _leaf("bs-shareholding", "Shareholding structure", ["mca"]),
             _leaf("bs-borrowings", "Borrowings", ["fs", "mca"]),
             _leaf("bs-fa", "Fixed assets", ["fs"]),
             _leaf("bs-intangibles", "Intangibles", ["fs"]),
             _leaf("bs-investments", "Investments", ["fs"]),
             _leaf("bs-inventories", "Inventories", ["fs"]),
             {"id": "bs-debtors", "title": "Sundry debtors", "needs": ["fs"], "children": [
                 _leaf("bs-ageing", "Ageing analysis of debtors", ["fs"]),
                 _leaf("bs-topdebtors", "Top debtors", ["ledger"]),
             ]},
             _leaf("bs-loans", "Loans and advances", ["fs"]),
             _leaf("bs-cash", "Cash and bank balances", ["fs", "bank"]),
             _leaf("bs-securities", "Marketable securities", ["fs"]),
             _leaf("bs-creditors", "Creditors", ["fs"]),
             _leaf("bs-provisions", "Provisions", ["fs"]),
             {"id": "bs-other", "title": "Other matters", "children": [
                 _leaf("bs-auditors", "Change in auditors and auditor qualifications", ["fs"]),
                 _leaf("bs-contingent", "Commitments, contingencies and litigation", ["fs"]),
             ]},
         ]},
     ]},
    {"id": "appendix", "number": "5", "title": "Appendix", "page": 32, "defaultOff": True,
     "children": [
         _leaf("ap-kmp", "Key managerial personnel", ["mca"]),
         _leaf("ap-loans", "Summary of loan agreements", ["fs", "mca"]),
         _leaf("ap-fin", "Summary financials", ["fs"]),
     ]},
]


# --- helpers -------------------------------------------------------------

def walk(nodes=None, parent=None, depth=0):
    """Yield (node, parent, depth) over the whole tree."""
    for node in (SECTIONS if nodes is None else nodes):
        yield node, parent, depth
        yield from walk(node.get("children", []), node, depth + 1)


def all_section_ids() -> list[str]:
    return [n["id"] for n, _p, _d in walk()]


def default_selection() -> dict[str, bool]:
    sel: dict[str, bool] = {}
    for node, parent, _d in walk():
        off = node.get("defaultOff") or (parent or {}).get("defaultOff")
        sel[node["id"]] = not off
    return sel


def fill_status(node: dict, imported: list[str]) -> str | None:
    """auto | partial | locked | manual, or None for grouping nodes."""
    needs = node.get("needs")
    if needs is None:
        return None
    if not needs:
        return "manual"
    have = [s for s in needs if s in imported]
    if len(have) == len(needs):
        return "auto"
    return "partial" if have else "locked"


def coverage(imported: list[str]) -> int:
    """Share of data-backed sections that the imported sources can fill."""
    total = score = 0.0
    for node, _p, _d in walk():
        needs = node.get("needs")
        if not needs:
            continue
        total += 1
        score += len([s for s in needs if s in imported]) / len(needs)
    return 0 if total == 0 else round(score / total * 100)
