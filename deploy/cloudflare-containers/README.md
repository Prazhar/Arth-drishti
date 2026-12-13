# Cloudflare Containers — parked

This directory holds a complete, working deployment for **Cloudflare
Containers**. It is **not the deployment path currently in use**, and is kept
only because the work is done and may be wanted later.

## Why it is parked

Extraction shells out to poppler's `pdftotext`, a native binary. Cloudflare
Workers cannot run native binaries or subprocesses, and the free Workers plan
caps CPU at 10 ms per invocation against a parse that takes 15–25 seconds. A
Container solves both — but **Containers require the Workers Paid plan**
($5/month); the free plan is not supported.

Since the pilot runs roughly ten documents in total and ends in a
presentation, paying for always-available compute buys nothing. Documents are
ingested offline and the results exported as static JSON, which is free, has
no cold start, and removes the chance of a parse failing live on stage.

## What is here

| File | Purpose |
|---|---|
| `Dockerfile` | python:3.11-slim + poppler-utils + the FastAPI app |
| `.dockerignore` | keeps test PDFs, the SQLite file and `.venv` out of the image |
| `wrangler.jsonc` | container (`standard-2`), Durable Object binding, R2 bucket |
| `worker/index.js` | routes every request to one named container instance |
| `package.json` | wrangler + `@cloudflare/containers` |
| `DEPLOY.md` | full runbook: tokens, secrets, commands, known gaps |

## If you revive it

The `Dockerfile` copies `api/requirements.txt` and `api/app`, so it must be
built **from the repository root**, not from this directory:

```bash
docker build -f deploy/cloudflare-containers/Dockerfile .
```

`wrangler.jsonc` likewise expects to run from the root; adjust the `main` and
`dockerfile` paths, or move these files back up before deploying.

Prerequisites, in order: enable R2, register a `workers.dev` subdomain,
activate the Workers Paid plan. See `DEPLOY.md`.
