"""Parse the primary financial statements out of a text-layer annual report.

Deliberately deterministic: no model is involved. Every value we emit carries
the page it came from and the raw line it was read off, so a reviewer can
always get back to the source.

The layout assumptions, verified against ITC's Report & Accounts FY23-FY26:
  - monetary values always carry two decimals; note numbers never do
  - the current-year column sits left of the prior-year column, so a simple
    character-offset split separates them
  - the first value on each side is the line item; a second value on the same
    side is the enclosing group's running subtotal
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

# Any number. Companies that report in whole crores (HUL) have no decimals at
# all, so decimals cannot be what identifies a value.
VALUE_RE = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?")
# A number that is certainly a monetary value, not a note reference: it carries
# a thousands separator or a decimal part. Used only to locate the columns.
ANCHOR_RE = re.compile(r"\(?-?\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\)?|\(?-?\d+\.\d+\)?")
# Column dates are written three different ways across filers: ITC and HUL use
# "31st March, 2026"; Asian Paints heads its columns "31.03.2026". Matching
# only the spelled-out form silently rejects the whole statement.
# Column dates are written three ways across filers: ITC and HUL use "31st
# March, 2026"; Asian Paints heads its balance sheet "31.03.2026" and its P&L
# "2025-26".
DATE_YEAR_RE = re.compile(
    r"3[01]\s*[./-]\s*0?3\s*[./-]\s*(\d{4})"      # 31.03.2026 / 31-3-2026
    r"|3[01](?:st|th)?\s+March,?\s+(\d{4})"        # 31st March, 2026
    r"|March\s+3[01],?\s+(\d{4})")                 # March 31, 2026
# A financial year written as a range resolves to its end year. Kept as a
# fallback only: "2015-16" also turns up in note prose, and treating it as a
# period would silently retitle the whole statement.
FY_RANGE_RE = re.compile(r"\b20(\d{2})\s*[-/]\s*(\d{2})\b")


def _distinct(values: list[str]) -> list[str]:
    seen, out = set(), []
    for v in values:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def _years(text: str, allow_range: bool = False) -> list[str]:
    """Distinct period years, in the order the page prints them.

    `allow_range` is opt-in because the "2015-16" form also appears in CARO
    and tax-dispute tables; enabling it everywhere lets those pages pose as a
    statement header. Only Asian Paints' P&L actually needs it.
    """
    dated = _distinct([next(g for g in m.groups() if g)
                       for m in DATE_YEAR_RE.finditer(text)])
    if len(dated) >= 2:
        return dated
    if not allow_range:
        return dated
    ranged = _distinct(["20" + m.group(2) for m in FY_RANGE_RE.finditer(text)])
    # Comparative columns are always consecutive years. Tax-dispute and CARO
    # tables list scattered years ("F.Y. 2013-14", "F.Y. 2017-18") and would
    # otherwise be mistaken for a statement header.
    if len(ranged) >= 2 and abs(int(ranged[0]) - int(ranged[1])) == 1:
        return ranged[:2]
    return dated


# A heading sits either at the start of a line or after a wide column gap —
# Asian Paints prints "Balance Sheet" and "Statement of Profit and Loss" beside
# each other, so the second never begins a line. The title is captured
# separately because the match itself starts at the whitespace run, and using
# match.start() would place a right-hand heading in the left-hand band.
_AT_COLUMN = r"(?:^|\s{6,})"
# Only the P&L is ever printed as the right-hand column of a shared page, so
# only it needs the loose column-boundary form. Allowing the balance sheet to
# match mid-line lets prose ("...comprise the Balance Sheet as at...") qualify
# ahead of the real statement.
STATEMENT_HEADS = {
    "balance_sheet": re.compile(
        r"^\s*(?P<title>(Standalone\s+)?Balance Sheet\b)", re.I | re.M),
    "profit_loss": re.compile(
        _AT_COLUMN + r"(?P<title>(Standalone\s+)?Statement of Profit (and|&) Loss\b)",
        re.I | re.M),
}
STATEMENT_END = re.compile(
    r"The accompanying notes|In terms of our report|As per our report"
    r"|^\s*Standalone Statement of Cash", re.I
)

# Value-free lines that open a group. Everything after one of these, until the
# next, belongs to that group — which is what lets us tell a current asset from
# a non-current one when both are labelled "Investments".
SECTION_RE = re.compile(
    r"^\s*(?P<name>"
    r"ASSETS|EQUITY AND LIABILITIES|"
    r"Non-?current assets|Current assets|"
    r"Non-?current liabilities|Current liabilities|"
    r"Equity|Liabilities|Income|Expenditure|Expenses"
    r")\s*$", re.I)

# Lines that are themselves totals, so they must not be summed as components.
# "Total outstanding dues of micro enterprises..." is a trade-payable line, not
# a subtotal, and excluding it silently breaks the group sum.
TOTAL_RE = re.compile(r"^\s*(?:total(?!\s+outstanding)|profit|earnings)\b", re.I)

# Column headers and page furniture that carry numbers but are not line items.
HEADER_RE = re.compile(
    r"\b(?:particulars|note|year ended|as at|\d+(?:st|nd|rd|th)\s+March)\b", re.I)


@dataclass
class LineItem:
    label: str
    current: float | None
    prior: float | None
    page: int
    raw: str
    section: str | None = None
    is_subtotal: bool = False


@dataclass
class ParsedStatement:
    kind: str
    current_year: str | None = None
    prior_year: str | None = None
    items: list[LineItem] = field(default_factory=list)
    # printed group subtotals, for checking our own arithmetic
    printed_subtotals: dict[str, tuple[float | None, float | None]] = field(default_factory=dict)


def pdf_to_pages(path: str) -> list[str]:
    """Text of each page, preserving layout. Requires poppler's pdftotext."""
    out = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        capture_output=True, text=True, check=True,
    ).stdout
    return out.split("\f")


def _to_float(token: str) -> float | None:
    neg = token.startswith("(") and token.endswith(")")
    cleaned = token.strip("()").replace(",", "").rstrip(".")
    if not cleaned or not any(ch.isdigit() for ch in cleaned):
        return None
    value = float(cleaned)
    return -value if neg else value


def _columns(line: str, cols: tuple[int, int, float]) -> tuple[list[float], list[float]]:
    """Values belonging to the current-year and prior-year columns.

    Matching on position rather than splitting the line in half does two jobs:
    it drops the note-reference column, and it ignores a neighbouring
    statement's figures when a page puts two tables side by side (HUL's layout
    interleaves the P&L and the OCI statement on the same text line).
    """
    c1, c2, tol = cols
    left: list[float] = []
    right: list[float] = []
    found: list[tuple[int, float]] = []
    for m in VALUE_RE.finditer(line):
        value = _to_float(m.group())
        if value is None:
            continue
        found.append((m.start(), value))
    for start, value in found:
        if abs(start - c1) <= tol:
            left.append(value)
        elif abs(start - c2) <= tol:
            right.append(value)

    # A totals row is often set in a heavier face, which shifts the whole row a
    # few characters right of the body rows — ITC's "TOTAL ASSETS" sits 12
    # columns right of the items above it, so the current-year figure lands
    # just inside its window and the prior-year figure just outside, and the
    # comparative was being dropped. The two year columns are a fixed distance
    # apart, so a value exactly that far from a matched one is its pair; a
    # neighbouring statement's figures do not preserve that spacing.
    if left and not right:
        anchor = next(s for s, _ in found if abs(s - c1) <= tol)
        for start, value in found:
            if abs(start - (anchor + (c2 - c1))) <= tol:
                right.append(value)
                break
    return left, right


def _median(xs: list[int]) -> int:
    xs = sorted(xs)
    return xs[len(xs) // 2]


def _bands(lines: list[str]) -> list[tuple[int, int]]:
    """Split a page into independent table areas.

    Some reports set two statements side by side — HUL puts assets and equity
    on one balance-sheet page, and the P&L beside the OCI statement — so a
    single text line holds rows from two unrelated tables. Each table has its
    own pair of year columns, so a wide gap between column clusters marks the
    boundary between them.
    """
    starts = sorted(m.start() for ln in lines for m in ANCHOR_RE.finditer(ln))
    if not starts:
        return [(0, 10_000)]

    clusters: list[list[int]] = [[starts[0]]]
    for pos in starts[1:]:
        if pos - clusters[-1][-1] <= 6:
            clusters[-1].append(pos)
        else:
            clusters.append([pos])
    centres = [sum(c) // len(c) for c in clusters if len(c) >= 3]
    if len(centres) < 4:
        return [(0, 10_000)]

    # Group the columns into tables: a gap wider than any within-table gap
    # (sub-item indents and group subtotals sit ~10-30 chars apart) starts a
    # new table.
    groups: list[list[int]] = [[centres[0]]]
    for a, b in zip(centres, centres[1:]):
        if b - a > 40:
            groups.append([b])
        else:
            groups[-1].append(b)
    if len(groups) < 2:
        return [(0, 10_000)]

    # A band ends just past its own last value column — not midway to the next
    # table, because the next table's labels begin well before its figures.
    bands, edge = [], 0
    for group in groups[:-1]:
        end = group[-1] + 10
        bands.append((edge, end))
        edge = end
    bands.append((edge, 10_000))
    return bands


def _value_columns(lines: list[str]) -> tuple[int, int, float] | None:
    """Locate the two year columns, and how far either side of them to look.

    Only rows carrying exactly two unambiguous values are used as anchors —
    the plain "item, this year, last year" rows. Rows with group subtotals or
    a second table alongside would otherwise drag the estimate off.
    """
    firsts, seconds = [], []
    for ln in lines:
        starts = [m.start() for m in ANCHOR_RE.finditer(ln)]
        if len(starts) == 2:
            firsts.append(starts[0])
            seconds.append(starts[1])
    if len(firsts) < 3:
        return None
    c1, c2 = _median(firsts), _median(seconds)
    if c2 <= c1:
        return None
    # Wide columns (ITC indents sub-items ~10 chars left of the subtotal) need
    # a generous window; tight ones must stay clear of the note column.
    return (c1, c2, min(14.0, (c2 - c1) / 3))


def _clean_label(line: str, cols: tuple[int, int, float] | None = None) -> str:
    """Text left of the first value column.

    Taking the whole line would swallow a neighbouring table's labels when a
    page sets two statements side by side, and would pick up stray note
    letters sitting between the label and the figures.
    """
    if cols is not None:
        line = line[: max(0, int(cols[0] - cols[2]))]
    label = VALUE_RE.sub("", line)
    label = re.sub(r"\s{2,}\d+[A-Z]?(,\s*\d+[A-Z]?)*\s*$", "", label)  # trailing note refs
    label = re.sub(r"^[\s\t]*", "", label)
    label = re.sub(r"^[IVX]{1,4}[\s\.\)]+", "", label)
    label = re.sub(r"^[\(\)IVXivx0-9a-dA-D\.\s]{0,12}?(?=[A-Z])", "", label, count=1)
    label = re.sub(r"\s{2,}", " ", label).strip(" .\t")
    # A note reference like "3A" loses its digits to the value strip above,
    # leaving a stray "A" (or "A, B") on the end of the label.
    label = re.sub(r"\s+[A-Z](,\s*[A-Z])*$", "", label)
    return re.sub(r"[\s\u2013\u2014-]+$", "", label).strip(" .,\t")


def _is_section_total(label: str, section: str) -> bool:
    """Is this line the printed total *for this group*?

    "TOTAL ASSETS" falls inside the Current assets block but closes the whole
    balance sheet, not the group — mistaking it for the group total drops the
    computed subtotal and takes every ratio built on it with it. Require the
    label to name the group.
    """
    if not TOTAL_RE.match(label):
        return False
    words = {w for w in re.split(r"[^a-z]+", section.lower()) if len(w) > 2}
    text = label.lower()
    return bool(words) and all(w in text for w in words)


def _is_continuation(label: str) -> bool:
    """A label that is really the tail of the line above it.

    Long P&L captions wrap, leaving fragments like "work-in-progress and
    intermediates" or "and small enterprises" stranded on their own line.
    """
    return bool(label) and (label[0].islower() or label.lower().startswith("and "))


def _read_band(lines: list[str], cols, page_no: int, result: ParsedStatement) -> None:
    """Read one table area into `result`."""
    section: str | None = None
    carry = ""
    components: dict[str, list[tuple[float | None, float | None]]] = {}
    printed_total: set[str] = set()

    for ln in lines:
        m = SECTION_RE.match(ln)
        if m:
            section = m.group("name").strip()
            carry = ""
            continue
        if HEADER_RE.search(ln[: int(cols[0] - cols[2])] or ln[:40]):
            continue

        label = _clean_label(ln, cols)
        left, right = _columns(ln, cols)
        cur = left[0] if left else None
        pri = right[0] if right else None

        # A label with no figures beside it: either a group heading, or a
        # caption whose figures sit on the next line. HUL wraps its trade
        # payable captions that way, putting the value on a line of its own
        # between two halves of the label.
        if cur is None and pri is None:
            if len(label) >= 3:
                carry = f"{carry} {label}".strip() if (carry and _is_continuation(label)) else label
            continue

        if carry and (_is_continuation(label) or len(label) < 3):
            label = f"{carry} {label}".strip()
        carry = ""
        if len(label) < 3:
            continue

        result.items.append(
            LineItem(label, cur, pri, page_no, ln.rstrip(), section=section))

        if section and _is_section_total(label, section):
            printed_total.add(section)
        elif section and not TOTAL_RE.match(label):
            components.setdefault(section, []).append((cur, pri))

    # Group subtotals are summed from their components rather than read off
    # the page, because which group a printed subtotal closes is ambiguous
    # when groups nest. The printed values are kept for cross-checking.
    for name, rows in components.items():
        # Where the statement prints its own group total (HUL's "Total -
        # Non-current assets (A)"), use that rather than adding a second row
        # saying the same thing.
        if len(rows) < 2 or name in printed_total:
            continue
        cur_sum = sum(v for v, _ in rows if v is not None)
        pri_sum = sum(v for _, v in rows if v is not None)
        result.items.append(LineItem(
            label=f"Total {name.lower()}",
            current=round(cur_sum, 2) if cur_sum else None,
            prior=round(pri_sum, 2) if pri_sum else None,
            page=page_no, raw=f"computed: sum of {len(rows)} items under {name}",
            section=name, is_subtotal=True,
        ))


def parse_statement(pages: list[str], kind: str) -> ParsedStatement:
    head = STATEMENT_HEADS[kind]
    result = ParsedStatement(kind=kind)

    for page_no, page in enumerate(pages, start=1):
        lines = page.split("\n")
        start = next((i for i, ln in enumerate(lines) if head.search(ln)), None)
        if start is None:
            continue

        block: list[str] = []
        for ln in lines[start + 1:]:
            if STATEMENT_END.search(ln):
                break
            block.append(ln)

        bands = _bands(block)

        # A page can hold two bands for one statement (HUL prints assets and
        # equity side by side) or two different statements (Asian Paints prints
        # the balance sheet beside the P&L). Only in the second case must we
        # restrict ourselves to one band — otherwise the other statement's rows
        # are read in as if they were ours.
        # Restrict to one band only when another statement's title sits on the
        # *same line* as ours — Asian Paints prints "Balance Sheet" and
        # "Statement of Profit and Loss" side by side. Merely mentioning the
        # other statement elsewhere on the page is not enough: HUL spreads one
        # balance sheet across two bands (assets | equity) and needs both.
        others = [rx for other, rx in STATEMENT_HEADS.items() if other != kind]
        if len(bands) > 1 and any(rx.search(lines[start]) for rx in others):
            at = head.search(lines[start]).start("title")
            bands = [b for b in bands if b[0] <= at < b[1]] or bands[:1]

        got_year = False
        for b0, b1 in bands:
            sliced = [ln[b0:b1] for ln in block]
            cols = _value_columns(sliced)
            if cols is None:
                continue
            if not got_year:
                edge = int(cols[1] + cols[2]) + 8
                years = _years("\n".join(ln[:edge] for ln in sliced[:26]),
                               allow_range=(kind == "profit_loss"))
                if len(years) >= 2:
                    result.current_year = f"FY{years[0][2:]}"
                    result.prior_year = f"FY{years[1][2:]}"
                    got_year = True
            _read_band(sliced, cols, page_no, result)

        if not got_year or not result.items:
            result.items.clear()
            result.printed_subtotals.clear()
            continue
        return result

    return result


def parse_pages(pages: list[str]) -> dict[str, ParsedStatement]:
    out = {kind: parse_statement(pages, kind) for kind in STATEMENT_HEADS}
    out["segment"] = parse_segments(pages)
    return out


def parse_report(path: str) -> dict[str, ParsedStatement]:
    return parse_pages(pdf_to_pages(path))


# --- segment reporting -----------------------------------------------------

SEGMENT_HEAD = re.compile(r"^\s*\d+\.\s*Segment Reporting", re.I)
SEGMENT_BLOCKS = {
    "segment_revenue": re.compile(r"^\s*1\.\s*Segment Revenue", re.I),
    "segment_result": re.compile(r"^\s*2\.\s*Segment Results", re.I),
}
SEGMENT_STOP = re.compile(r"^\s*3\.\s*Other Information", re.I)
# rows that aggregate or reconcile rather than describe a business
SEGMENT_SKIP = re.compile(
    r"^(segment total|eliminations?|gross revenue|total$|.*- total$|unallocated|"
    r"profit |tax expense|finance costs|interest earned|exceptional)", re.I)
YEAR_PAIR_RE = re.compile(r"\b(20\d{2})\b")


def parse_segments(pages: list[str]) -> ParsedStatement:
    """Revenue and result by business segment, from the segment reporting note.

    The segment table has six value columns (external / inter-segment / total,
    for each of two years), so the two-column split used for the primary
    statements does not apply. Values are matched to the nearest "Total"
    heading instead.
    """
    result = ParsedStatement(kind="segment")

    for page_no, page in enumerate(pages, start=1):
        lines = page.split("\n")
        if not any(SEGMENT_HEAD.search(ln) for ln in lines):
            continue

        header = next((ln for ln in lines
                       if "External" in ln and ln.count("Total") >= 2), None)
        if header is None:
            continue
        total_cols = [m.start() for m in re.finditer(r"Total", header)][:2]

        years = YEAR_PAIR_RE.findall(
            next((ln for ln in lines if len(YEAR_PAIR_RE.findall(ln)) >= 2), ""))
        if len(years) >= 2:
            result.current_year = f"FY{years[0][2:]}"
            result.prior_year = f"FY{years[1][2:]}"

        block: str | None = None
        for ln in lines:
            if SEGMENT_STOP.search(ln):
                break
            # Everything after the segment total is reconciliation — finance
            # costs, interest earned, tax — not a business line. Without this
            # a wrapped reconciling caption is captured as a segment.
            if re.match(r"\s*(Segment Total|Eliminations?)\b", ln, re.I):
                block = None
                continue
            matched = next((k for k, rx in SEGMENT_BLOCKS.items() if rx.search(ln)), None)
            if matched:
                block = matched
                continue
            if block is None or not VALUE_RE.search(ln):
                continue

            label = _clean_label(ln)
            if len(label) < 3 or SEGMENT_SKIP.match(label):
                continue

            found = [(m.start(), v) for m in VALUE_RE.finditer(ln)
                     if (v := _to_float(m.group())) is not None]
            picked = []
            for col in total_cols:
                near = min(found, key=lambda t: abs(t[0] - col), default=None)
                picked.append(near[1] if near and abs(near[0] - col) < 26 else None)

            if picked[0] is None and picked[1] is None:
                continue
            result.items.append(LineItem(
                label=label, current=picked[0], prior=picked[1],
                page=page_no, raw=ln.rstrip(), section=block,
            ))
        if result.items:
            return result
    return result
