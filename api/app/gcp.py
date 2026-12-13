"""Google Cloud credentials, without a dependency.

On Cloud Run the container's own service account identity is available from
the metadata server; locally gcloud supplies the same thing. Either way there
is no key file to manage.
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.request

METADATA_TOKEN = ("http://metadata.google.internal/computeMetadata/v1/instance/"
                  "service-account/token")
METADATA_PROJECT = "http://metadata.google.internal/computeMetadata/v1/project/project-id"

_token: tuple[str, float] | None = None
_project: str | None = None


def access_token() -> str | None:
    """An OAuth token, cached until shortly before it expires."""
    global _token
    if _token and _token[1] > time.time() + 60:
        return _token[0]
    try:
        request = urllib.request.Request(METADATA_TOKEN, headers={"Metadata-Flavor": "Google"})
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


def project_id() -> str | None:
    global _project
    if _project:
        return _project
    import os
    _project = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCP_PROJECT")
    if _project:
        return _project
    try:
        request = urllib.request.Request(METADATA_PROJECT, headers={"Metadata-Flavor": "Google"})
        with urllib.request.urlopen(request, timeout=2) as response:
            _project = response.read().decode()
            return _project
    except Exception:
        pass
    try:
        out = subprocess.run(["gcloud", "config", "get-value", "project"],
                             capture_output=True, text=True, timeout=15)
        _project = (out.stdout or "").strip() or None
    except Exception:
        _project = None
    return _project
