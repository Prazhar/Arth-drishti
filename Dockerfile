# Active deployment: Google Cloud Run.
# Extraction shells out to poppler's pdftotext, so this needs a container with
# a native binary — not an edge/serverless runtime.
FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY api/app ./app

ENV PYTHONUNBUFFERED=1

# Cloud Run injects PORT and will not route traffic to a container listening
# anywhere else. Shell form so the variable expands.
EXPOSE 8080
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1
