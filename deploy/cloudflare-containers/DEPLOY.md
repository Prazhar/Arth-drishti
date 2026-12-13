# Deploying DiligenceDesk to Cloudflare

Two pieces: the React app on **Pages**, and the FastAPI extractor on
**Containers**. It is a container rather than a Worker because extraction
shells out to poppler's `pdftotext`, which Workers cannot run.

**No authentication.** Decided deliberately: this deployment handles published
annual reports only — ITC, HUL, Asian Paints — so there is nothing confidential
to protect. The app has no login of its own and nothing sits in front of it.

That changes the day a client's own documents are uploaded. At that point put
Cloudflare Access in front of both hostnames before anything else.

---

## What I need from you

| # | Item | Where to get it |
|---|---|---|
| 1 | **Account ID** | Cloudflare dashboard → right sidebar on any account page |
| 2 | **Scoped API token** | My Profile → API Tokens → Create Token → Custom. Permissions below. Not the Global API Key. |
| 3 | **R2 S3 credentials** | R2 → Manage R2 API Tokens → Create. Gives an access key id + secret. The container reaches R2 over the S3 API, so the Worker binding alone is not enough. |
| 4 | **Rotated Gemini key** | The one in our chat is burned — issue a new one at aistudio.google.com |
| 5 | **Postgres URL** *(optional)* | Neon or Supabase free tier. Without it we stay on SQLite on the container disk — fine for a pilot, lost on restart. |
| 6 | **Domain** *(optional)* | Otherwise we use the free `*.pages.dev` and `*.workers.dev` hostnames |
| 7 | **Workers Paid plan active** | Containers are not on the free plan |

### API token permissions

```
Account · Cloudflare Pages   · Edit
Account · Workers Scripts    · Edit
Account · Workers R2 Storage · Edit
Account · Account Settings   · Read
```

Send it as `CLOUDFLARE_API_TOKEN`; never paste it into a file in this repo.

---

## What is already written

- `Dockerfile` — python:3.11-slim + poppler-utils + the app
- `.dockerignore` — keeps the 2.7 GB of local test PDFs and the dev SQLite file out of the image
- `wrangler.jsonc` — container (`standard-2`: 1 vCPU / 6 GiB / 12 GB disk), Durable Object binding, R2 bucket
- `worker/index.js` — routes every request to one named container instance
- `api/app/storage.py` — local disk in dev, R2 in the container
- `api/requirements.txt`

### Why one instance, and what it costs

All requests go to a single named instance so an engagement's in-flight
extraction, its SQLite file and its temp files stay together. Scaling past one
means moving to Postgres first — that is what item 5 is for.

`standard-2` gives a full vCPU. Extraction is CPU-bound: a 400-page report
takes roughly 25 seconds, and a half-vCPU instance roughly doubles that.

---

## Deploy

```bash
export CLOUDFLARE_API_TOKEN=...        # from step 2
export CLOUDFLARE_ACCOUNT_ID=...       # from step 1

npm install
npx wrangler r2 bucket create diligencedesk-documents

# container secrets
npx wrangler secret put R2_ACCOUNT_ID
npx wrangler secret put R2_ACCESS_KEY_ID
npx wrangler secret put R2_SECRET_ACCESS_KEY
npx wrangler secret put GEMINI_API_KEY
npx wrangler secret put DATABASE_URL        # only if using Postgres
npx wrangler secret put CORS_ORIGINS        # the Pages URL

npm run deploy:api                           # Docker must be running
npm run deploy:web
```

Allow a few minutes after the first container deploy before requests succeed.

---

## Known gaps before real client data

Fine for a pilot on public filings; each must be closed before a client
document is uploaded.

- **No authentication.** Anyone with the URL can read every engagement — and
  upload. Uploads cost CPU and R2 storage, so an open endpoint is an abuse and
  billing risk even with nothing confidential in it.
- **SQLite on container disk is not durable** across restarts until item 5 is
  done.
- **Free-tier Gemini may train on inputs.** Public annual reports are fine; a
  client's unfiled trial balance is not. Check the billing tier first.
- **No per-user separation.** There are no users; every visitor sees everything.
