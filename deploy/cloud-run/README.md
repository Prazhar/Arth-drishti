# Deploying to Google Cloud Run

The active deployment. Cloud Run is used rather than an edge runtime because
extraction shells out to poppler's `pdftotext` — a native binary — and one
parse holds a CPU for 15–25 seconds. Both rule out Workers-style platforms.

Cloud Run builds from source with Cloud Build, so **Docker is not needed
locally**.

## What you provision

| # | Item | Notes |
|---|---|---|
| 1 | **A GCP project** | Billing enabled. The free tier still applies; a card is required to activate it. |
| 2 | **`gcloud auth login`** | Interactive, so run it yourself |
| 3 | **A secret for the Gemini key** | `gcloud secrets create gemini-api-key --data-file=-` then paste the key and press Ctrl-D |
| 4 | *(stage 2)* **A Postgres URL** | Neon or Supabase free tier. Without it the database resets on every cold start. |
| 5 | *(stage 2)* **Object storage** | R2 over its S3 API, or GCS. Without it, uploads live on the container's ephemeral disk. |

Roles needed on the account: `roles/run.admin`, `roles/cloudbuild.builds.editor`,
`roles/artifactregistry.admin`, `roles/secretmanager.admin`,
`roles/iam.serviceAccountUser`.

## Stage 1 — get it live

Ephemeral storage and SQLite. Everything works; engagements are lost when the
instance scales to zero. Enough to see it running end to end.

```bash
export PROJECT_ID=your-project-id
export REGION=asia-south1              # Mumbai
./deploy/cloud-run/deploy.sh
```

The script enables the required APIs, builds remotely, deploys, and prints the
service URL.

## Stage 2 — make it durable

```bash
export DATABASE_URL='postgresql+psycopg://user:pass@host/db'
export STORAGE_BACKEND=r2
export CORS_ORIGINS='https://arth-drishti.pages.dev'
./deploy/cloud-run/deploy.sh
```

Add the storage credentials as secrets alongside the Gemini key:
`R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`.

## The frontend

Cloudflare Pages, free, no card:

```bash
cd diligencedesk
VITE_API=https://<cloud-run-url> npm run build
npx wrangler pages deploy dist --project-name arth-drishti
```

Set `CORS_ORIGINS` on the API to the Pages URL afterwards and redeploy.

## Sizing, and why

`--cpu 2 --memory 4Gi --concurrency 4 --timeout 600 --max-instances 3`

Concurrency matters most. Cloud Run defaults to 80 requests per instance, but a
parse is CPU-bound for 15–25 seconds — at the default, uploads queue behind
each other on one container and time out. Four keeps them honest.

The 600-second timeout covers a 400-page report on a cold instance. Scale to
zero is the default, so an idle service costs nothing.

## Known gaps at deploy time

- **No authentication.** `--allow-unauthenticated` makes the API public.
  Acceptable for published filings; add Cloud Run IAM or an API key before any
  client document is uploaded.
- **CSV and XLSX are accepted but never parsed** — `pipeline.py` skips
  anything that is not a PDF. The upload cards advertise formats that are
  silently ignored.
- **No OCR**, so a scanned PDF yields nothing.
