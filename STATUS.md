# Arth Drishti — status and handoff

अर्थ दृष्टि, "financial sight". Automated financial due diligence for Indian
companies: ingest annual-report PDFs, produce a CRISIL/CARE-style FDD report
where every figure traces back to the page it came from.

Last worked on: **14 December 2026**. Everything below was verified against the
live system on that date, not recalled.

---

## Where it runs

| Piece | Where | Notes |
|---|---|---|
| Frontend | https://arth-drishti.pages.dev | Cloudflare Pages, React + Vite + Tailwind v4 |
| API | https://arth-drishti-api-939236959104.asia-south1.run.app | Cloud Run, Mumbai, revision `00013-qh7` |
| Database | Neon Postgres 18.7 | project `round-star-41229063`, org `org-green-surf-78234432`, ap-southeast-1 |
| Documents | `gs://arth-drishti-documents-939236959104` | asia-south1, CORS for the Pages origin and localhost:5173 |
| Repo | https://github.com/Prazhar/Arth-drishti | push as **Prazhar**, never Prakhar-zoop |
| GCP project | `project-f7bd02aa-9872-42ec-b92` | "My First Project", number 939236959104 |

Secrets in Secret Manager: `database-url`, `gemini-api-key`. Both are read by
Cloud Run; neither is in the repo.

Deploy with:

```bash
export PROJECT_ID='project-f7bd02aa-9872-42ec-b92' REGION='asia-south1' CORS_ORIGINS='*'
./deploy/cloud-run/deploy.sh
```

---

## What works

Upload a PDF annual report, get a populated report. Verified end to end on the
deployed service, not just locally.

**Four filers extract cleanly, zero exceptions each:**

| Filer | Facts | Mapped | Periods |
|---|---|---|---|
| ITC FY23 | 197 | 175 | FY22, FY23 |
| ITC FY25 | 213 | 180 | FY24, FY25 |
| HUL FY26 | 175 | 126 | FY25, FY26 |
| Asian Paints FY26 | 169 | 131 | FY25, FY26 |
| ITC 4-year combined | 704 | 597 | FY22–FY26, 192 metrics |

The 41 findings on the ITC multi-year run are **genuine** — real restatements
from the FY25 hotels demerger, not parser faults.

Large uploads go browser → GCS directly via a resumable session, bypassing
Cloud Run's 32 MiB request cap. A 45 MB report uploads and extracts; it used to
return 413.

Data survives a redeploy. Verified by deploying twice and re-reading.

---

## Fixed on 13–14 December

Six commits, `8bde76e` → `a568b54`.

1. **GCS credentials on Cloud Run** (`1b5c274`). The metadata path for the
   instance identity is `/instance/service-accounts/` — *plural*. Singular
   returns 404, so the token lookup silently fell through to the gcloud
   fallback, which exists locally but not in a container. Every deployed
   revision had been failing.
2. **Shifted totals rows lost their comparative** (`e46e568`). A totals row is
   often set in a heavier face, shifting it a few characters right of the body
   rows. ITC's `TOTAL ASSETS` sits 12 columns right, so the current year landed
   just inside the column window (12 ≤ 12.67) and the prior year just outside
   (13 > 12.67). The two year columns are a fixed distance apart, so a value
   exactly that far from a matched one is now taken as its pair.
3. **Balance-sheet identity ran for a period of `None`** (`e46e568`). Narrative
   facts (CIN, auditor, registered office) carry no period and were seeding the
   key set, so every run emitted two bogus blocked checks.
4. **Asian Paints' whole P&L read as unextracted** (`e46e568`). It never prints
   "Revenue from operations", only products / services / other operating.
   `pl.revenue` is an anchor concept, so its absence condemned the statement.
   `DERIVED` in `concepts.py` rebuilds a total from components, only where the
   total itself was not extracted for that period and document.
5. **Postgres was not actually usable** (`e4850ee`). Hosted Postgres hands out
   `postgresql://`, which SQLAlchemy maps to psycopg2 — we ship psycopg 3.
   Also added `pool_pre_ping`/`pool_recycle` for Neon's autosuspend. And
   `deploy.sh` passed `--set-env-vars` twice, where the second *replaces* the
   first, so setting `DATABASE_URL` would have silently wiped `STORAGE_BACKEND`
   and `GCS_BUCKET`.
6. **Moved off ephemeral SQLite** (`a568b54`). Container-local SQLite meant
   every revision destroyed every engagement — this bit for real mid-session.

---

## Gemini: resolved, and the trap to avoid

**It works, on the free tier, at zero cost.** Key is version 2 of the
`gemini-api-key` secret.

The confusion that ate most of a session: AI Studio billing is a **separate
wallet from Cloud Billing**. `My First Project` is on AI Studio "Tier 1" with
its own credit balance showing "Buy credits" — GCP credits never reach it, so
every key minted against that project returned `402 prepayment credits
depleted`, including one created inside the GCP project with
`generativelanguage` enabled. Vertex AI returns 404 on every Gemini model in
every region for that project.

The fix was a key from **`Default Gemini Project` (`gen-lang-client-0799740947`),
which sits on Free tier**. Check https://ai.studio/projects first next time —
that one screen would have saved several rounds.

Upgrading the GCP billing account to paid was **not necessary** and bought
nothing. The ₹27k trial credits expire ~March 2027 and will likely go unused.

`gemini-2.5-flash` is retired for new users. The code defaults to
`gemini-3.5-flash-lite`, which works.

### What the LLM is actually for

It is a **fallback**, not the extractor. In `auto` mode it fires only when the
deterministic parser returns nothing for a statement
(`pipeline.py:122-125`, balance sheet and P&L only).

Forcing `EXTRACTOR=llm` on ITC 2025 is measurably worse:

| | Deterministic | LLM-only |
|---|---|---|
| Facts mapped | 180 / 213 | 129 / 235 |
| Balance-sheet identity | passes | **fails both years** |
| Revenue | 74,236.07 | 74,236.07 ✓ |

It gets headline figures right but loses group structure, so subtotals stop
reconciling. For a due-diligence document, numbers that don't add up are worse
than no numbers. Keep deterministic first.

---

## What is left — in priority order

### 1. CSV/XLSX are advertised but silently discarded — do this first

`pipeline.py:108` does a bare `continue` on any non-PDF. No exception, no
warning, no record. Meanwhile `catalog.py` advertises `.pdf,.xlsx,.xls,.csv` on
"Audited financials" and `.xlsx,.xls,.csv` on "Trial balance / ledgers".

So: upload a trial balance → extraction reports `ready` → section renders
empty. **This is the only failure mode that looks like success**, which makes it
worse than an error, and it is the one most likely to be hit in a demo.

Cheap fix (under an hour): narrow the `accept` strings so the UI won't take
them, and make the pipeline record a visible exception for any file it skips.
That turns a silent wrong answer into an honest one. Real spreadsheet parsing
is a separate, larger feature.

### 2. No cash flow statement
Appears in `dashboard.py` only as an area marked unavailable. The FDD checklist
asks for it explicitly (section A, item 6). The P&L and balance-sheet parsers
work; this is the same pattern applied to a third statement.

### 3. No OCR
Scanned PDFs yield nothing. All four test filers are digital so it hasn't bitten,
but it will on an unlisted company's filing — which is the actual FDD use case.
Note the LLM does **not** help here: it receives `pdftotext` output, not images.

### 4. The API is open to the world
IAM binding is `allUsers`; `CORS_ORIGINS=*`. Anyone with the URL can create
engagements, upload into the GCS bucket, and read every engagement in Neon.
Tightening CORS to the Pages origin is one line. Real auth is about a day.
Fine for a demo, not for a client's accounts.

### 5. Extraction is slow
~540s for the 45 MB ITC report against a 600s Cloud Run timeout. It passes, but
a larger file or a cold start could exceed it.

### 6. No eval harness
Every regression check so far has been re-running four PDFs by hand and reading
the counts. That is how the column-shift bug was caught, but it will not catch a
subtle value change.

### Smaller
- Neon is in Singapore, Cloud Run in Mumbai — ~40ms per query.
- `sections.js` and `catalog.py` still duplicate the section tree.
- `assets.total` has no FY22 value; the FY23 report's TOTAL ASSETS row yields
  only one value, so the identity check never fires for FY22.

---

## Credential hygiene — outstanding

Several credentials were pasted into the session transcript at
`~/.claude/projects/-Users-prakhar-keshari-Desktop-Zoop-Finance-DDR/*.jsonl`.
None are in the repo. Rotate when convenient:

- **Live Gemini key** — working, free tier, from `Default Gemini Project`.
  Rotate from AI Studio.
- **Dead Gemini key** on `My First Project` (key id
  `0091c7a5-cabd-49fd-8ad1-b30db0cbc120`) — returns 402. Delete:
  ```bash
  gcloud alpha services api-keys delete 0091c7a5-cabd-49fd-8ad1-b30db0cbc120 \
    --project=project-f7bd02aa-9872-42ec-b92
  ```
- **GitHub PAT** (Prazhar, admin on the repo) — recovered from the transcript to
  push. Rotate.
- **Cloudflare tokens** — the valid one is `cfut_`-prefixed, not `cfk_`.

Git is configured so a bare `git push` asks for a **Prazhar** credential rather
than reusing the Prakhar-zoop keychain entry
(`credential.https://github.com.username = Prazhar`). The keychain has no
Prazhar entry, so pushes still need the token passed in. To fix permanently:
`gh auth login --hostname github.com --git-protocol https --web`, choosing Prazhar.

---

## Running it locally

```bash
cd api
./.venv/bin/uvicorn app.main:app --port 8000      # SQLite by default
# against Neon instead:
export DATABASE_URL=$(grep '^DATABASE_URL=' ../.env.local | cut -d= -f2-)
```

Ingest without the UI:

```bash
cd api
EXTRACTOR=deterministic DATABASE_URL="sqlite:////tmp/x.db" \
  ./.venv/bin/python -m scripts.ingest "ITC" ../ITC-Report-and-Accounts-202{3,4,5,6}.pdf
```

`EXTRACTOR` is `auto` (default), `deterministic`, or `llm`.

**Regression check before any parser change** — two fixes have regressed other
filers before being scoped, so run all four and compare fact counts and
exception counts against the table above:

```bash
for f in ../ITC-Report-and-Accounts-2023.pdf ../ITC-Report-and-Accounts-2025.pdf \
         ../annual-report-2025-26.pdf ../Asian-Paints-rev-ar-25-26.pdf; do
  rm -f /tmp/rt.db
  EXTRACTOR=deterministic DATABASE_URL="sqlite:////tmp/rt.db" \
    ./.venv/bin/python -m scripts.ingest "t" "$f" 2>&1 | grep -E '^facts|^exceptions'
done
```

---

## Design decisions worth not relitigating

- **Deterministic parser first, LLM only as fallback.** Measured, not assumed —
  see the table above.
- **No company-specific code.** Every mention of ITC/HUL/Asian Paints in the
  source is a comment explaining which filer motivated a rule. Hardcoding
  acronyms was tried and removed.
- **Tri-state check verdicts** — PASS / FAIL / BLOCKED_MISSING_INPUT. A check
  with no inputs is not a pass. This exists because a balance-sheet identity test
  once ran with no inputs on one filer and liquidity ratios silently vanished on
  another.
- **Group subtotals are summed from components** and validated against the
  printed total, so a missed line item fails loudly instead of quietly skewing
  every ratio built on that group.
- **Commentary is templated, never model-generated**, so no number in the report
  can be hallucinated.
