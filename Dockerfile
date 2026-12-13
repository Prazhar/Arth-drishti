# The extractor shells out to poppler's pdftotext, which is why this runs as a
# container rather than on Workers.
FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY api/app ./app

ENV PYTHONUNBUFFERED=1 \
    PORT=8000 \
    STORAGE_BACKEND=r2

EXPOSE 8000

# One worker: PDF parsing is CPU-bound and the container is sized by vCPU, so
# extra workers would contend rather than help.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
