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

# The documented hostname does not always resolve inside a slim image, so the
# link-local address is tried as well — it is the same server either way.
METADATA_HOSTS = ("metadata.google.internal", "169.254.169.254")
TOKEN_PATH = "/computeMetadata/v1/instance/service-accounts/default/token"
PROJECT_PATH = "/computeMetadata/v1/project/project-id"


def _metadata(path: str, timeout: int = 3):
    last: Exception | None = None
    for host in METADATA_HOSTS:
        try:
            request = urllib.request.Request(
                f"http://{host}{path}", headers={"Metadata-Flavor": "Google"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last = exc
    raise RuntimeError(f"metadata server unreachable: {last}")

_token: tuple[str, float] | None = None
_project: str | None = None


last_error: str = ""


def access_token() -> str | None:
    """An OAuth token, cached until shortly before it expires."""
    global last_error
    global _token
    if _token and _token[1] > time.time() + 60:
        return _token[0]
    try:
        payload = json.loads(_metadata(TOKEN_PATH))
        _token = (payload["access_token"], time.time() + int(payload.get("expires_in", 3000)))
        return _token[0]
    except Exception as exc:
        last_error = str(exc)[:160]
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
        _project = _metadata(PROJECT_PATH, timeout=2).decode()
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
