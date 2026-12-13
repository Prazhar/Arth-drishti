"""Minimal Gemini client.

Deliberately thin and dependency-free: one JSON-returning call with retries.
The API is flaky at this tier — 503 "high demand" and intermittent 404s are
both common — so every call backs off and retries rather than failing the
extraction run.

The key is read from the environment and never written to disk:

    export GEMINI_API_KEY='...'
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
RETRY_STATUSES = {404, 429, 500, 502, 503, 504}


class LLMUnavailable(RuntimeError):
    pass


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY"))


def generate_json(prompt: str, *, model: str | None = None, schema: dict | None = None,
                  attempts: int = 4, timeout: int = 90):
    """Send a prompt, get parsed JSON back. Raises LLMUnavailable on failure.

    Pass `schema` to constrain the response shape. Asking for JSON without one
    is unreliable — the model returned a bare list instead of the requested
    object on one of two test documents.
    """
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMUnavailable("GEMINI_API_KEY is not set")

    config = {"temperature": 0, "responseMimeType": "application/json"}
    if schema:
        config["responseSchema"] = schema
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": config,
    }).encode()

    last = ""
    for attempt in range(attempts):
        request = urllib.request.Request(
            ENDPOINT.format(model=model or DEFAULT_MODEL),
            data=body,
            headers={"Content-Type": "application/json",
                     "x-goog-api-key": key},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            usage = payload.get("usageMetadata", {})
            return json.loads(text), usage
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            if exc.code not in RETRY_STATUSES:
                raise LLMUnavailable(f"{last}: {exc.read()[:200]!r}") from exc
        except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
            last = type(exc).__name__
        time.sleep(1.5 * (attempt + 1))

    raise LLMUnavailable(f"gave up after {attempts} attempts ({last})")
