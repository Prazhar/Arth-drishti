#!/usr/bin/env bash
# Deploy the API to Cloud Run. Builds remotely, so local Docker is not needed.
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-asia-south1}"          # Mumbai
SERVICE="${SERVICE:-arth-drishti-api}"

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
                       artifactregistry.googleapis.com secretmanager.googleapis.com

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
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest" \
  --set-env-vars "STORAGE_BACKEND=${STORAGE_BACKEND:-gcs},GCS_BUCKET=${GCS_BUCKET:-arth-drishti-documents-939236959104},CORS_ORIGINS=${CORS_ORIGINS:-*}" \
  ${DATABASE_URL:+--set-env-vars "DATABASE_URL=$DATABASE_URL"}

gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)'
