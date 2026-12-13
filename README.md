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

Two readers, in order.

**The deterministic parser runs first.** Statements are located by heading,
then table structure is inferred from character positions in the text layer:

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

**A language model reads the page when the parser cannot.** An unfamiliar
column arrangement or an unusually phrased heading produces nothing from the
rules, and an empty statement is worse than a slower one. The fallback finds
the page by content rather than by heading, and returns the same structure.

The parser stays first because on layouts it handles it is free, instant and
reproducible, and the model is none of those. Measured on ITC and Asian
Paints, the two agree on **100 of 100** mapped figures, including the Asian
Paints page that prints the balance sheet beside the P&L.

Model output is trusted no further than rule output: group subtotals are
summed on our side either way, and both must satisfy the same reconciliation
checks. The model is explicitly told not to calculate anything.

Set `EXTRACTOR` to change this: `auto` (default), `deterministic` to never
call the model, or `llm` to force it — useful for comparing the two on a
document you are unsure about.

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

## Running it locally

### 1. Prerequisites

Python 3.11+, Node 20+, and **poppler** — the extractor shells out to
`pdftotext`, so nothing works without it.

**macOS**
```bash
brew install poppler
```

**Debian / Ubuntu**
```bash
sudo apt-get install poppler-utils
```

**Windows** — pick whichever package manager you have:
```powershell
scoop install poppler
choco install poppler
conda install -c conda-forge poppler
```
Without one, download a build from
[poppler-windows releases](https://github.com/oschwartz10612/poppler-windows/releases),
unzip it, and add its `Library\bin` directory to your `PATH`.

Confirm it worked — this must print a version, on every platform:
```
pdftotext -v
```

### 2. Clone and install

```bash
git clone https://github.com/Prazhar/Arth-drishti.git
cd Arth-drishti
```

**macOS / Linux**
```bash
cd api
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

cd ../diligencedesk
npm install
```

**Windows (PowerShell)**
```powershell
cd api
py -3.11 -m venv .venv
.venv\Scripts\pip install -r requirements.txt

cd ..\diligencedesk
npm install
```

The virtual environment's interpreter lives at `.venv/bin/` on macOS and Linux
and `.venv\Scripts\` on Windows. Every command below is written for the
former — substitute the latter on Windows.

### 3. Get an annual report

**The repository contains no PDFs** — they are large and freely available, so
they are deliberately excluded. Download one or more from a company's investor
relations page, or from the BSE or NSE corporate filings sections.

The three filers this has been verified against are ITC, Hindustan Unilever
and Asian Paints. Standalone (not consolidated) statements are what the
parser reads.

### 4. Ingest

Multiple years of the same company go into **one** engagement — comparing a
year against its own later filing is what surfaces restatements.

```bash
cd api
./.venv/bin/python -m scripts.ingest "ITC Limited" \
    ~/reports/itc-2023.pdf ~/reports/itc-2024.pdf \
    ~/reports/itc-2025.pdf ~/reports/itc-2026.pdf
```

On Windows:
```powershell
cd api
.venv\Scripts\python -m scripts.ingest "ITC Limited" `
    C:\reports\itc-2023.pdf C:\reports\itc-2024.pdf `
    C:\reports\itc-2025.pdf C:\reports\itc-2026.pdf
```

It prints what it found:

```
facts       704  (597 mapped to concepts)
subtotals   40
duplicates  0
periods     ['FY22', 'FY23', 'FY24', 'FY25', 'FY26']
exceptions  40
```

A low fact count or an empty `periods` list means the parser did not find the
statements — see Troubleshooting. A SQLite database is created at
`api/diligencedesk.db` on first run; delete it to start clean.

### 5. Run both services

**macOS / Linux**
```bash
cd api && ./.venv/bin/uvicorn app.main:app --port 8000     # terminal 1
cd diligencedesk && npm run dev                            # terminal 2
```

**Windows (PowerShell)**
```powershell
cd api; .venv\Scripts\uvicorn app.main:app --port 8000      # terminal 1
cd diligencedesk; npm run dev                               # terminal 2
```

Open **http://localhost:5173**. The frontend expects the API on
`http://localhost:8000`; override with `VITE_API` if you move it.

You can also create an engagement and upload PDFs through the UI instead of
the CLI — same pipeline, with a progress indicator while it parses.

### 6. Reading the output

Open the engagement and start at **Executive Summary**: verdict counts, key
indicators and a scorecard linking into each section. Every section with a
computed verdict shows its charts, a trend reading, and the positives and
concerns that follow. *View data* on any section reveals the extracted line
items behind it.

### Optional: the concept-mapping assistant

```bash
export GEMINI_API_KEY=...            # macOS / Linux
$env:GEMINI_API_KEY = "..."          # Windows PowerShell
```

Set it in the shell that starts uvicorn — never in a file, never committed.
Use your own key; none is bundled.

| Variable | Default | Notes |
|---|---|---|
| `GEMINI_API_KEY` | *(unset)* | Required to enable the assistant. Without it the endpoint returns 503 and everything else works normally. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Any model your key can reach. Free-tier keys are rate-limited and occasionally return 503; the client retries with backoff. |
| `EXTRACTOR` | `auto` | `auto` falls back to the model only when the parser finds nothing. `deterministic` never calls it. `llm` forces it. |

**This talks to Google only.** The client posts to
`generativelanguage.googleapis.com` and authenticates with `x-goog-api-key`,
so an OpenAI, Anthropic or Groq key will not work as a drop-in. Supporting
OpenAI-compatible providers would mean adding one alternative request shape in
`api/app/llm/client.py` — everything above it already works against a closed
concept vocabulary and does not care which model answered.

Be aware that free API tiers commonly permit the provider to train on your
inputs. Published annual reports are unaffected; a client's unfiled accounts
are not.

Then `POST /engagements/{id}/map-concepts` proposes concepts for labels the
rules did not recognise. Proposals are stored unconfirmed and reach no figure
until confirmed via `PATCH /concept-mappings/{id}`. Everything works without
it.

### Troubleshooting

| Symptom | Cause |
|---|---|
| `pdftotext not found on PATH` | poppler is not installed, or on Windows its `bin` directory was never added to `PATH` — see step 1 |
| Few facts, `periods []` | the parser did not locate the statements. Likely a scanned PDF with no text layer (unsupported), a consolidated-only report, or a layout not yet handled |
| `facts` but `exceptions 0` on one report | expected — the restatement check needs at least two years |
| Frontend loads but is empty | the API is not running, or `VITE_API` points elsewhere |
| Numbers look wrong | check the balance-sheet identity result in the ingest output before trusting anything downstream |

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

Setting `GEMINI_API_KEY` enables two things: the extraction fallback described
above, and a concept-mapping assistant for printed labels the deterministic
rules do not recognise.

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
