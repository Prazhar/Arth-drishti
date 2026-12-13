"""Where uploaded documents live.

Local disk in development; R2 in the container, because a container's disk is
ephemeral and a 45 MB annual report should survive a restart.

The container cannot use the Worker's R2 binding — that only exists inside the
Worker runtime — so it talks to R2 over the S3 API instead.
"""
from __future__ import annotations

import contextlib
import json
import os
import pathlib
import tempfile
import urllib.parse
import urllib.request

BACKEND = os.getenv("STORAGE_BACKEND", "local")
GCS_BUCKET = os.getenv("GCS_BUCKET", "")
LOCAL_ROOT = pathlib.Path(
    os.getenv("STORAGE_ROOT", pathlib.Path(__file__).resolve().parent.parent / "storage"))
BUCKET = os.getenv("R2_BUCKET", "diligencedesk-documents")

_client = None


def _s3():
    global _client
    if _client is None:
        import boto3

        account = os.environ["R2_ACCOUNT_ID"]
        _client = boto3.client(
            "s3",
            endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
            aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
            region_name="auto",
        )
    return _client


def _gcs(method: str, url: str, data: bytes | None = None, headers: dict | None = None):
    from app import gcp
    token = gcp.access_token()
    if not token:
        raise RuntimeError(f"no Google credentials for GCS ({gcp.last_error or 'unknown'})")
    request = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {token}", **(headers or {})})
    return urllib.request.urlopen(request, timeout=120)


def start_resumable_upload(key: str, content_type: str = "application/pdf") -> str:
    """A URI the browser can PUT a file to directly.

    Cloud Run caps an HTTP/1 request body at 32 MiB, and annual reports
    regularly exceed that — ITC's is 44.8 MB. Routing the bytes straight to
    storage sidesteps the limit entirely and keeps 45 MB transfers off the
    API, which is both cheaper and faster.
    """
    url = (f"https://storage.googleapis.com/upload/storage/v1/b/{GCS_BUCKET}/o"
           f"?uploadType=resumable&name={urllib.parse.quote(key, safe='')}")
    body = json.dumps({"name": key, "contentType": content_type}).encode()
    with _gcs("POST", url, body, {"Content-Type": "application/json; charset=UTF-8",
                                  "X-Upload-Content-Type": content_type}) as response:
        location = response.headers.get("Location")
    if not location:
        raise RuntimeError("GCS did not return an upload session URI")
    return location


def object_info(key: str) -> dict:
    url = (f"https://storage.googleapis.com/storage/v1/b/{GCS_BUCKET}/o/"
           f"{urllib.parse.quote(key, safe='')}")
    with _gcs("GET", url) as response:
        return json.load(response)


def put(key: str, data: bytes) -> str:
    """Store bytes, returning the reference to keep on the Document row."""
    if BACKEND == "gcs":
        url = (f"https://storage.googleapis.com/upload/storage/v1/b/{GCS_BUCKET}/o"
               f"?uploadType=media&name={urllib.parse.quote(key, safe='')}")
        _gcs("POST", url, data, {"Content-Type": "application/octet-stream"}).close()
        return f"gs://{GCS_BUCKET}/{key}"
    if BACKEND == "r2":
        _s3().put_object(Bucket=BUCKET, Key=key, Body=data)
        return f"r2://{BUCKET}/{key}"
    path = LOCAL_ROOT / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


def delete(ref: str | None) -> None:
    if not ref:
        return
    if ref.startswith("gs://"):
        bucket, _, key = ref[5:].partition("/")
        with contextlib.suppress(Exception):
            _gcs("DELETE", f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/"
                           f"{urllib.parse.quote(key, safe='')}").close()
        return
    if ref.startswith("r2://"):
        _, _, rest = ref.partition("r2://")
        bucket, _, key = rest.partition("/")
        with contextlib.suppress(Exception):
            _s3().delete_object(Bucket=bucket, Key=key)
        return
    pathlib.Path(ref).unlink(missing_ok=True)


@contextlib.contextmanager
def as_local_file(ref: str):
    """A real path on disk, because pdftotext takes a filename, not bytes.

    Local refs are handed back untouched; R2 objects are streamed to a temp
    file that is removed when the caller is done with it.
    """
    if ref.startswith("gs://"):
        bucket, _, key = ref[5:].partition("/")
        handle = tempfile.NamedTemporaryFile(
            suffix=pathlib.Path(key).suffix or ".pdf", delete=False)
        try:
            handle.close()
            url = (f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/"
                   f"{urllib.parse.quote(key, safe='')}?alt=media")
            with _gcs("GET", url) as response, open(handle.name, "wb") as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
            yield handle.name
        finally:
            pathlib.Path(handle.name).unlink(missing_ok=True)
        return

    if not ref.startswith("r2://"):
        yield ref
        return

    _, _, rest = ref.partition("r2://")
    bucket, _, key = rest.partition("/")
    suffix = pathlib.Path(key).suffix or ".pdf"
    handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        handle.close()
        _s3().download_file(bucket, key, handle.name)
        yield handle.name
    finally:
        pathlib.Path(handle.name).unlink(missing_ok=True)
