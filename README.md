# Arth Drishti

**Generates financial due diligence reports from Indian annual reports.
Deterministic PDF extraction, derived metrics and reconciliation checks —
every figure traceable to its source page.**

---

## The problem

A financial due diligence engagement starts with a few hundred pages of
audited filings and ends with a report: the financials spread into comparable
years, ratios computed, inconsistencies flagged, and a view formed on each
part of the business. The reading and arithmetic take weeks, and almost all of
it is mechanical.

Arth Drishti does the mechanical part. It reads the annual report, extracts
the statements, computes the metrics, runs the reconciliations, and assembles
a sectioned report in the shape of the agency reports it was modelled on
(CRISIL and CARE).

## The principle

**A number that cannot cite its source is not shown.**

Every extracted fact records the document, page and the raw line of text it
was read from. Every metric records the fact ids and the formula behind it.
Every sentence of commentary records the metrics it was built from. A figure
with no provenance never reaches the report.

This is also why **no language model generates any number, sentence or
verdict**. The analysis in a real FDD report is formulaic —

> "Inventory days increased to 203 in FY26 from 139 in FY22."

— which is a calculation, not prose. Templates over computed metrics produce
that sentence reproducibly; a model would produce something similar and
unverifiable.

---

## Pipeline

```
annual report PDF
   │
   ├── extract     statements, segments, products, directors, company identity
   │               → facts, each with document · page · raw line · confidence
   │
   ├── map         printed labels → canonical concepts, scoped by statement group
   │               (so a current asset is never confused with a non-current one)
   │
   ├── compute     growth · margins · common-size · working-capital days ·
   │               liquidity · leverage · returns · segment mix
   │               → each metric records its input fact ids and formula
   │
   ├── check       balance sheet balances · cross-year restatements ·
   │               group subtotals tie to the printed total
   │
   └── report      verdicts, trend readings, positives and concerns per section
```

### Extraction

Statements are located by heading, then table structure is inferred from
character positions in the text layer:

- **Value columns are found by clustering** the positions of unambiguous
  numbers, so the note-reference column is never mistaken for a figure.
- **Pages carrying two statements side by side are split into bands.** HUL
  prints assets beside equity; Asian Paints prints the balance sheet beside
  the P&L.
- **Captions wrapping across lines are rejoined**, including the case where
  the figure sits alone on the middle line of a three-line caption.
- **Group headings are tracked**, so "Investments" under *Current assets* and
  "Investments" under *Non-current assets* are distinct concepts.
- **Group subtotals are summed from their components and checked against the
  printed total.** This is the strongest signal available without ground
  truth: if a line item is missed, the group comes up short and the check
  fails loudly rather than quietly corrupting every ratio built on it.

Period columns are read in whichever form the filer uses —
`31st March, 2026`, `31.03.2026`, or `2025-26`.

Beyond the primary statements it also extracts **segment reporting**,
**revenue by product**, and a **narrative layer**: company identity decoded
from the CIN (incorporation year, state, listing status, constitution),
directors with name, age and DIN, the statutory auditor, and board meetings
held.

### Checks

| Check | What it catches |
|---|---|
| Balance sheet balances | total assets vs total equity and liabilities |
| Balance sheet identity | extracted groups summing to the printed total |
| Cross-year restatements | a prior-year comparative that disagrees with that year's own filing |

The restatement check compares the same concept across different reports. On
ITC it correctly surfaces the FY24 revenue restatement of ₹70,105 cr →
₹67,292 cr caused by the demerger of the Hotels business — a real finding,
caught mechanically, without being told to look for it.

### The report

An **Executive Summary** carries verdict counts, the headline movement, key
indicators and a scorecard. Below it, a 54-section tree follows the agency
report structure, with 22 sections backed by a computed verdict —
*Favourable*, *Mixed*, *Concern*, *Review* or *No material change* — plus
charts, a trend reading and the positives and concerns that follow from the
numbers. Underlying data sits behind a toggle on each section.

---

## Running it

Requires Python 3.11+, Node 20+, and `poppler-utils` for `pdftotext`.

```bash
# backend
cd api
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/uvicorn app.main:app --port 8000

# ingest a report (repeat for each year)
./.venv/bin/python -m scripts.ingest "Company Name" /path/to/annual-report.pdf

# frontend
cd ../diligencedesk
npm install
npm run dev          # http://localhost:5173
```

Multiple years of the same company should be ingested into one engagement —
that is what enables the restatement check and multi-year trends.

### Layout

```
api/
  app/
    extract/      statements · segments · narrative · concepts · pipeline
    analysis/     metrics · commentary · dashboard
    checks/       reconciliation rules
    llm/          optional concept-mapping assistant
    models.py     Fact · Metric · Narrative · Exception · Document
  scripts/        ingest CLI
diligencedesk/
  src/
    screens/      new engagement · workspace
    components/   charts (hand-rolled SVG) · area analysis · profile
deploy/
  cloudflare-containers/   parked alternative deployment
```

---

## Status

Verified against three filers. All pass the balance-sheet identity check.

| Company | Periods | Facts | Mapped | Metrics |
|---|---|---|---|---|
| ITC | FY22–FY26 | 704 | 597 | 181 |
| Hindustan Unilever | FY25–FY26 | 175 | 126 | 42 |
| Asian Paints | FY25–FY26 | 166 | 123 | 24 |

## Limitations

Stated plainly, because they matter more than the feature list.

- **Generalisation is the main risk.** Every new filer has broken something.
  Asian Paints alone needed four fixes: it dates its balance sheet columns
  `31.03.2026`, heads its P&L `2025-26`, prints the balance sheet beside the
  P&L on one page, and repeats its period dates below the original scan
  window. Two of those fixes regressed the other two filers before being
  scoped correctly.
- **A check with missing inputs currently passes silently.** This has caused
  false confidence twice — once where a balance-sheet identity check ran with
  no inputs, once where liquidity ratios silently disappeared. Tri-state
  verdicts (`PASS` / `FAIL` / `BLOCKED_MISSING_INPUT`) are the next work.
- **No OCR.** A scanned PDF with no text layer yields nothing.
- **Cash flow statements are not extracted**, so quality-of-earnings work is
  incomplete and that section of the report reads "not available".
- **Narrative prose** from glossy multi-column opening spreads does not
  extract readably. Those sections provide structured facts and a pointer to
  the right pages, and are left for a reviewer to write.
- **No evaluation harness.** Correctness is currently established by
  inspection and by the internal consistency checks, not against a labelled
  ground truth.
- **No authentication and no multi-tenancy.** Suitable for public filings;
  not for client documents as it stands.

## The optional model layer

Setting `GEMINI_API_KEY` enables one thing: a concept-mapping assistant for
printed labels the deterministic rules do not recognise.

It is deliberately constrained. It may only choose from the existing concept
vocabulary or answer null; anything outside the vocabulary is discarded. Its
proposals are stored **unconfirmed** and reach no figure until a reviewer
accepts them. The balance-sheet identity check is the backstop — a wrong
mapping stops the groups adding up.

It currently has **zero confirmed mappings**, so it affects no number in any
report. Removing `app/llm/` entirely would change nothing about the output.

## Deployment

Documents are ingested offline and the results served read-only. Parsing a
400-page report takes 15–25 seconds of CPU, which is the single most likely
thing to fail during a live demonstration, and there is no reason to take
that risk.

A complete Cloudflare Containers deployment exists under
`deploy/cloudflare-containers/` but is **not in use** — Containers require a
paid plan, and for a pilot of this size static export is free and more
reliable. See that directory's README.

## Reference

The report structure follows two published agency reports used as models: a
CRISIL *Company Analysis and Financial Due Diligence* report and a CARE *Due
Diligence Report*, together with a standard FDD information-request checklist.
