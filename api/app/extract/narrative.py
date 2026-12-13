"""Pull the qualitative sections out of an annual report.

Three things the financial statements cannot give us:

  * who the company is — the information block at the front (CIN, registered
    office, auditors) plus a background excerpt
  * how it is governed — the Report on Corporate Governance
  * who runs it — the directors, identified by DIN

Layouts differ far more here than in the primary statements: ITC prints a
directors' section with "Name (age), DIN: nnnnnnnn", HUL mentions directors
inline as "Mr. Name (DIN: nnnnnnnn)" with no ages at all. So the anchors are
things that cannot vary — the CIN format, the 8-digit DIN — rather than
headings or page numbers.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from app.extract.statements import VALUE_RE, _columns, _value_columns

# A CIN is fixed-format, which makes it the most reliable anchor in the file.
CIN_RE = re.compile(r"\b([LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6})\b")

# "Sanjiv Puri (63), DIN: 00280529" — a dedicated directors' section. Names use
# single spaces and must start at a column boundary, so an adjacent column's
# words do not get glued onto the front.
DIRECTOR_AGED_RE = re.compile(
    r"(?:^|\s{2,})([A-Z][A-Za-z.'’]+(?: [A-Z][A-Za-z.'’]+){1,3})"
    r" \((\d{2})\), ?DIN[:\s]+(\d{8})", re.M)
# "Mr. Rohit Jawa (DIN: 10063590)" — mentioned inline in the narrative.
DIRECTOR_INLINE_RE = re.compile(
    r"(?:Mr|Ms|Mrs|Dr|Shri|Smt)\.? ([A-Z][A-Za-z.'’]+(?: [A-Z][A-Za-z.'’]+){0,3})"
    r" ?\(?DIN ?[:\s] ?(\d{8})\)?")

NAME_NOISE = {"appointment", "reappointment", "of", "and", "the",
              "mr", "ms", "mrs", "dr", "shri", "smt"}

GOVERNANCE_HEAD = re.compile(r"Report on Corporate Governance", re.I)
MDNA_HEAD = re.compile(r"Management Discussion and Analysis", re.I)
BOARD_MEETINGS_RE = re.compile(
    r"\b(\w+|\d+)\s*(?:\(\d+\)\s*)?meetings? of the Board\b[^.]{0,60}?\b(?:were|was) held", re.I)
REG_OFFICE_RE = re.compile(r"Registered Office\s*:?\s*(.{10,120})", re.I)
WEBSITE_RE = re.compile(r"\bwww\.[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# The firm name is the line that is followed by "Chartered Accountants" —
# anchoring on the "Statutory Auditors" heading alone picks up a committee
# member list instead.
AUDITOR_RE = re.compile(r"\n\s*([A-Z][^\n]{2,60}?)\s*\n\s*Chartered Accountants")

WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}

STATES = {
    "AP": "Andhra Pradesh", "AR": "Arunachal Pradesh", "AS": "Assam", "BR": "Bihar",
    "CH": "Chandigarh", "CT": "Chhattisgarh", "DL": "Delhi", "GA": "Goa", "GJ": "Gujarat",
    "HR": "Haryana", "HP": "Himachal Pradesh", "JH": "Jharkhand", "JK": "Jammu & Kashmir",
    "KA": "Karnataka", "KL": "Kerala", "MH": "Maharashtra", "ML": "Meghalaya",
    "MP": "Madhya Pradesh", "MN": "Manipur", "MZ": "Mizoram", "NL": "Nagaland",
    "OR": "Odisha", "PB": "Punjab", "PY": "Puducherry", "RJ": "Rajasthan",
    "SK": "Sikkim", "TN": "Tamil Nadu", "TG": "Telangana", "TR": "Tripura",
    "UP": "Uttar Pradesh", "UT": "Uttarakhand", "WB": "West Bengal",
}
COMPANY_TYPE = {"PLC": "public limited company", "PTC": "private limited company",
                "OPC": "one person company", "FLC": "financial lease company",
                "GAP": "general association public", "SGC": "state government company",
                "NPL": "not-for-profit company", "ULL": "unlimited liability company"}


# Where the report breaks revenue down by what it actually sells.
PRODUCT_HEAD = re.compile(
    r"Gross Revenue from sale of products|Segment-?wise Revenue from operations|"
    r"Revenue from sale of products and services", re.I)
# "(a) Home Care include Fabric Solutions, Home and Hygiene, etc."
SEGMENT_DEF_RE = re.compile(
    r"^\s*\(([a-z])\)\s+([A-Z][A-Za-z&' -]{2,38}?)\s+includes?\s+(.{4,90}?)(?:\s*,?\s*etc\.?)?\s*$",
    re.M)
# Rows that are aggregates, reconciling items or table furniture rather than
# something the company sells. Filtering these is also how the product note is
# told apart from the segment-results note, which repeats the same headings.
PRODUCT_SKIP = re.compile(
    r"^(total|gross revenue|less|\*|#|net of|includes|sale of|other operating|"
    r"revenue from|the company has|year ended|st march|as at|particulars|"
    r"segment (total|results|revenue|assets|liabilities)|eliminations?|"
    r"unallocated|profit|loss|tax expense|finance costs|share of|exceptional|"
    r"other information|interest|depreciation|capital expenditure|"
    r"\(?[a-z]\)?$)|.*\bTotal$", re.I)
# Everything past these belongs to a different disclosure.
# The product note carries a note number ("22B. Gross Revenue from sale of
# products and services"); the same phrase also appears as a row label inside
# the segment note, which has more rows but is not a product breakdown — so
# prefer the numbered heading rather than whichever page yields most rows.
PRODUCT_NOTE_RE = re.compile(
    r"^\s*\d{1,2}[A-Z]?\.\s*(?:Gross\s+)?Revenue from sale of products", re.I | re.M)
TABLE_FURNITURE = {"NOTE", "NOTES", "PARTICULARS", "SUBSIDIARIES", "TOTAL",
                   "ASSETS", "LIABILITIES", "YEAR ENDED", "CURRENT"}
PRODUCT_STOP = re.compile(r"Additional Information by Geograph|Revenue by geograph|"
                          r"^\s*2[0-9]\.\s|non-current assets", re.I)


@dataclass
class Product:
    name: str
    value: float | None = None
    category: str | None = None
    includes: str | None = None


@dataclass
class Director:
    din: str
    name: str
    age: int | None = None


@dataclass
class Narrative:
    cin: str | None = None
    incorporated: int | None = None
    state: str | None = None
    listed: bool | None = None
    company_type: str | None = None
    registered_office: str | None = None
    website: str | None = None
    auditor: str | None = None
    background: str = ""
    governance: str = ""
    board_meetings: int | None = None
    directors: list[Director] = field(default_factory=list)
    products: list[Product] = field(default_factory=list)
    page_hints: dict = field(default_factory=dict)


def _clean_name(raw: str) -> str:
    words = [w for w in raw.split() if w.lower().strip(".") not in NAME_NOISE]
    return " ".join(words).strip(" .,")


def _readable(block: str, limit: int = 2400) -> str:
    """Drop the fragments that multi-column layout leaves behind.

    Glossy front sections interleave columns, so a line of six words next to a
    caption is noise. Keeping only substantial lines gives prose a reviewer can
    actually read and edit.
    """
    kept = []
    for line in block.split("\n"):
        text = line.strip()
        if len(text) < 45 or text.count("  ") > 3:
            continue
        if sum(c.isdigit() for c in text) > len(text) * 0.3:
            continue
        if text.lower().startswith(("contents", "click ", "salient features")):
            continue
        kept.append(re.sub(r"\s{2,}", " ", text))
        if sum(len(k) for k in kept) > limit:
            break
    return " ".join(kept)


def extract_products(pages: list[str]) -> list[Product]:
    """Revenue by what the company sells.

    ITC prints a note of product categories under group headings ("FMCG" ->
    "Cigarettes etc.", "Branded Packaged Food Products"); HUL names its
    segments and then says what each one includes. Both give the product names
    a business overview needs, so take whichever the report has.
    """
    text = "\n".join(pages)
    describes = {m.group(2).strip(): m.group(3).strip(" .,")
                 for m in SEGMENT_DEF_RE.finditer(text)}

    # The phrase appears in the P&L and in the segment note as well as on the
    # note itself, so try every candidate page and keep whichever yields the
    # most product rows.
    candidates = [i for i, p in enumerate(pages) if PRODUCT_HEAD.search(p)]
    numbered = [i for i in candidates if PRODUCT_NOTE_RE.search(pages[i])]
    best: list[Product] = []
    for page_no in (numbered or candidates):
        rows = _read_products(pages[page_no], describes,
                              prefer=PRODUCT_NOTE_RE if numbered else None)
        if len(rows) > len(best):
            best = rows
    return best


def _read_products(page: str, describes: dict[str, str], prefer=None) -> list[Product]:
    lines = page.split("\n")
    head = prefer or PRODUCT_HEAD
    start = next((i for i, ln in enumerate(lines) if head.search(ln)), None)
    if start is None:
        return []
    block = []
    for ln in lines[start + 1:start + 44]:
        if PRODUCT_STOP.search(ln):
            break
        block.append(ln)
    cols = _value_columns(block)
    if cols is None:
        return []

    products: list[Product] = []
    category: str | None = None
    carry = ""
    for ln in block:
        # Strip the indent first: cutting at the first run of two or more
        # spaces would otherwise chop the whole label off an indented row.
        label = VALUE_RE.sub("", ln).strip()
        label = re.sub(r"^[\u2013\u2014-]+\s*", "", label)
        label = re.sub(r"\s{2,}.*$", "", label).strip(" .,")
        if not label or PRODUCT_SKIP.match(label):
            continue
        left, _right = _columns(ln, cols)
        if not left:
            # A line with no figure is either a group heading or the first half
            # of a caption whose figure sits on the next line. An unclosed
            # bracket or a trailing comma means it is the latter.
            unclosed = label.count("(") > label.count(")")
            if (unclosed or label.endswith(",")) and len(label) < 100 \
                    and not label.endswith("."):
                carry = label
            elif 2 < len(label) < 40 and not label.endswith((":", ".")) \
                    and label.upper() not in TABLE_FURNITURE:
                category, carry = label, ""
            continue
        # Only glue the carried text on when this label really is a tail —
        # a closing bracket with no opener, or a lower-case start.
        if carry and (label.count(")") > label.count("(") or label[:1].islower()):
            label = f"{carry} {label}".strip()
        carry = ""
        if len(label) < 3:
            continue
        products.append(Product(
            name=label, value=left[0], category=category,
            includes=describes.get(label)))
    return products


def extract(pages: list[str]) -> Narrative:
    text = "\n".join(pages)
    out = Narrative()

    # --- identity -------------------------------------------------------
    cins = CIN_RE.findall(text)
    if cins:
        # Subsidiaries' CINs appear too; the company's own repeats the most.
        out.cin = Counter(cins).most_common(1)[0][0]
        out.listed = out.cin[0] == "L"
        out.state = STATES.get(out.cin[6:8], out.cin[6:8])
        out.incorporated = int(out.cin[8:12])
        out.company_type = COMPANY_TYPE.get(out.cin[12:15])

    office = REG_OFFICE_RE.search(text)
    if office:
        out.registered_office = re.sub(r"\s{2,}", " ", office.group(1)).strip(" .,")
    sites = [w for w in WEBSITE_RE.findall(text) if "gov" not in w and "sebi" not in w]
    if sites:
        out.website = Counter(sites).most_common(1)[0][0]
    auditor = AUDITOR_RE.search(text)
    if auditor:
        name = re.sub(r"\s{2,}", " ", auditor.group(1)).strip(" .,")
        out.auditor = re.sub(r"^(For|M/s\.?)\s+", "", name, flags=re.I)

    # --- where the formal reports begin ---------------------------------
    gov_page = next((i for i, p in enumerate(pages)
                     if len(GOVERNANCE_HEAD.findall(p)) >= 1 and i > 2), None)
    front_end = gov_page if gov_page else min(len(pages), 30)
    out.page_hints = {"front_pages": [1, front_end], "governance_page": gov_page}

    # Deliberately no prose excerpt for the background.
    #
    # The opening pages are narrow multi-column spreads; extracted linearly they
    # interleave captions and body text into fragments, and anchoring on the
    # MD&A heading instead lands on the audit-committee charter. Tried both —
    # neither produces text worth putting in a report. What is reliable is the
    # structured identity above plus a pointer to where a reader should look,
    # so that is what we give them. Readable prose here needs the model layer.
    mdna_page = next((i for i, p in enumerate(pages)
                      if MDNA_HEAD.search(p) and i > (gov_page or 0)), None)
    out.page_hints["mdna_page"] = mdna_page

    # The governance report does survive extraction where its columns are wide
    # enough — keep the excerpt only when it reads as prose rather than as
    # fragments, so a thin result is omitted rather than shown as filler.
    if gov_page is not None:
        excerpt = _readable("\n".join(pages[gov_page:gov_page + 12]), limit=1800)
        out.governance = excerpt if len(excerpt) >= 600 else ""

    meetings = BOARD_MEETINGS_RE.search(text)
    if meetings:
        token = meetings.group(1).lower()
        out.board_meetings = WORD_NUMBERS.get(token, int(token) if token.isdigit() else None)

    # --- directors ------------------------------------------------------
    found: dict[str, Director] = {}
    for m in DIRECTOR_AGED_RE.finditer(text):
        name = _clean_name(m.group(1))
        if len(name.split()) >= 2:
            found[m.group(3)] = Director(m.group(3), name, int(m.group(2)))
    inline: dict[str, list[str]] = {}
    for m in DIRECTOR_INLINE_RE.finditer(text):
        name = _clean_name(m.group(1))
        if len(name.split()) >= 2:
            inline.setdefault(m.group(2), []).append(name)
    for din, names in inline.items():
        found.setdefault(din, Director(din, Counter(names).most_common(1)[0][0]))

    out.directors = sorted(found.values(), key=lambda d: d.name)
    out.products = extract_products(pages)
    return out


def business_overview(n: Narrative) -> str:
    """A business overview assembled from what the report states about itself.

    Identity comes from the CIN and the information block; what the company
    sells comes from the revenue-by-product note. Nothing here is written —
    every clause is a fact with a source page behind it.
    """
    bits: list[str] = []

    identity = []
    if n.listed is not None:
        identity.append("listed" if n.listed else "unlisted")
    if n.company_type:
        identity.append(n.company_type)
    opening = "The company is a " + " ".join(identity) if identity else "The company is"
    if n.incorporated:
        opening += f" incorporated in {n.incorporated}"
        if n.state:
            opening += f" in {n.state}"
    if n.registered_office:
        opening += f", with its registered office at {n.registered_office}"
    bits.append(opening.rstrip(",") + ".")

    if n.products:
        total = sum(p.value for p in n.products if p.value) or 0
        groups: dict[str, float] = {}
        for p in n.products:
            if p.value:
                groups[p.category or p.name] = groups.get(p.category or p.name, 0) + p.value
        ranked = sorted(groups.items(), key=lambda kv: -kv[1])
        def pct(v):
            share = v / total * 100
            return "<1%" if 0 < share < 0.5 else f"{share:.0f}%"

        if total:
            share = ", ".join(f"{name} {pct(value)}" for name, value in ranked[:4])
            bits.append(
                f"It reported gross revenue of Rs {total:,.0f} cr from "
                f"{len(ranked)} business line{'s' if len(ranked) != 1 else ''} — {share}.")

        # Lead with the largest lines; the catch-all "Others" buckets carry the
        # parentheses but say the least about the business.
        biggest = sorted((p for p in n.products if p.value), key=lambda p: -p.value)[:4]
        if biggest:
            detail = "; ".join(
                f"{p.name.split('(')[0].strip()} ({p.includes})" if p.includes
                else p.name for p in biggest)
            bits.append(f"The largest product lines are {detail}.")

    if n.directors:
        bits.append(f"The board has {len(n.directors)} directors"
                    + (f" and met {n.board_meetings} times during the year."
                       if n.board_meetings else "."))
    return " ".join(bits)
