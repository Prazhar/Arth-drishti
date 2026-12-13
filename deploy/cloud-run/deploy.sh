#!/usr/bin/env bash
# Deploy the API to Cloud Run. Builds remotely, so local Docker is not needed.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-asia-south1}"          # Mumbai
SERVICE="${SERVICE:-arth-drishti-api}"

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
                       artifactregistry.googleapis.com secretmanager.googleapis.com

# The connection string carries a password, so it lives in Secret Manager
# rather than an env var that `gcloud run services describe` would print.
# Without it the container falls back to SQLite on local disk, which every
# deploy destroys — fine for a smoke test, not for real engagements.
SECRETS="GEMINI_API_KEY=gemini-api-key:latest"
if gcloud secrets describe database-url >/dev/null 2>&1; then
  SECRETS="$SECRETS,DATABASE_URL=database-url:latest"
else
  echo "warning: no 'database-url' secret — deploying with ephemeral SQLite" >&2
fi

# One parse holds a CPU for 15-25 seconds, so keep concurrency low: the
# default of 80 would queue requests behind each other on one instance.
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --cpu 2 \
  --memory 4Gi \
  --concurrency 4 \
  --timeout 600 \
  --max-instances 3 \
  --set-secrets "$SECRETS" \
  --set-env-vars "STORAGE_BACKEND=${STORAGE_BACKEND:-gcs},GCS_BUCKET=${GCS_BUCKET:-arth-drishti-documents-939236959104},CORS_ORIGINS=${CORS_ORIGINS:-*}"

gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)'
