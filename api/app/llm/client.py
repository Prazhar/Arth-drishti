"""Minimal Gemini client, over Vertex AI or AI Studio.

Vertex is preferred and is tried first. It authenticates with the service
account the container already runs as — on Cloud Run a token comes from the
metadata server, locally from gcloud — so there is no API key to store,
rotate or leak, and usage bills to the project's normal GCP account rather
than to a separate prepaid balance.

AI Studio with GEMINI_API_KEY remains as a fallback for running outside GCP.

Deliberately dependency-free: one JSON-returning call with retries. The API is
flaky at this tier — 503 "high demand" and intermittent 404s are both common —
so every call backs off rather than failing the extraction run.
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
VERTEX_LOCATION = os.getenv("VERTEX_LOCATION", "global")
RETRY_STATUSES = {404, 429, 500, 502, 503, 504}

AI_STUDIO = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
VERTEX = ("https://{host}/v1/projects/{project}/locations/{location}"
          "/publishers/google/models/{model}:generateContent")
METADATA = ("http://metadata.google.internal/computeMetadata/v1/instance/"
            "service-account/token")

_token: tuple[str, float] | None = None
# Vertex refuses projects whose billing account is not an "eligible paid"
# one — a trial account gets 403 on every model. That is permanent for the
# process, so note it once and use AI Studio instead of retrying forever.
_vertex_blocked = False


class LLMUnavailable(RuntimeError):
    pass


def _project() -> str | None:
    project = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCP_PROJECT")
    if project:
        return project
    try:  # on Cloud Run the metadata server knows
        request = urllib.request.Request(
            "http://metadata.google.internal/computeMetadata/v1/project/project-id",
            headers={"Metadata-Flavor": "Google"})
        with urllib.request.urlopen(request, timeout=2) as response:
            return response.read().decode()
    except Exception:
        pass
    try:
        out = subprocess.run(["gcloud", "config", "get-value", "project"],
                             capture_output=True, text=True, timeout=15)
        return (out.stdout or "").strip() or None
    except Exception:
        return None


def _access_token() -> str | None:
    """An OAuth token for Vertex, cached until shortly before it expires."""
    global _token
    if _token and _token[1] > time.time() + 60:
        return _token[0]
    try:
        request = urllib.request.Request(METADATA, headers={"Metadata-Flavor": "Google"})
        with urllib.request.urlopen(request, timeout=3) as response:
            payload = json.load(response)
        _token = (payload["access_token"], time.time() + int(payload.get("expires_in", 3000)))
        return _token[0]
    except Exception:
        pass
    try:
        out = subprocess.run(["gcloud", "auth", "print-access-token"],
                             capture_output=True, text=True, timeout=30)
        token = (out.stdout or "").strip()
        if token:
            _token = (token, time.time() + 2700)
            return token
    except Exception:
        pass
    return None


def available() -> bool:
    return bool(not _vertex_blocked and _access_token() and _project()) \
        or bool(os.getenv("GEMINI_API_KEY"))


def _endpoint(model: str) -> tuple[str, dict]:
    """Where to send the request, and the headers that authenticate it."""
    token, project = _access_token(), _project()
    if token and project and not _vertex_blocked:
        host = ("aiplatform.googleapis.com" if VERTEX_LOCATION == "global"
                else f"{VERTEX_LOCATION}-aiplatform.googleapis.com")
        return (VERTEX.format(host=host, project=project,
                              location=VERTEX_LOCATION, model=model),
                {"Authorization": f"Bearer {token}"})

    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMUnavailable(
            "no credentials: neither a Google service account nor GEMINI_API_KEY")
    return AI_STUDIO.format(model=model), {"x-goog-api-key": key}


def generate_json(prompt: str, *, model: str | None = None, schema: dict | None = None,
                  attempts: int = 4, timeout: int = 90):
    """Send a prompt, get parsed JSON back. Raises LLMUnavailable on failure.

    Pass `schema` to constrain the response shape. Asking for JSON without one
    is unreliable — the model returned a bare list instead of the requested
    object on one of two test documents.
    """
    config = {"temperature": 0, "responseMimeType": "application/json"}
    if schema:
        config["responseSchema"] = schema
    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": config,
    }).encode()

    last = ""
    for attempt in range(attempts):
        url, auth = _endpoint(model or DEFAULT_MODEL)
        request = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json", **auth})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text), payload.get("usageMetadata", {})
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            detail = exc.read()[:200]
            if exc.code in (401, 403) and "aiplatform" in url:
                # Not retryable and not transient: fall through to AI Studio.
                global _vertex_blocked
                _vertex_blocked = True
                last = f"Vertex unavailable ({detail.decode(errors='replace')[:90]})"
                continue
            if exc.code not in RETRY_STATUSES:
                raise LLMUnavailable(f"{last}: {detail!r}") from exc
        except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
            last = type(exc).__name__
        time.sleep(1.5 * (attempt + 1))

    raise LLMUnavailable(f"gave up after {attempts} attempts ({last})")
