"""Where uploaded documents live.

Local disk in development; R2 in the container, because a container's disk is
ephemeral and a 45 MB annual report should survive a restart.

The container cannot use the Worker's R2 binding — that only exists inside the
Worker runtime — so it talks to R2 over the S3 API instead.
"""
from __future__ import annotations

import contextlib
import os
import pathlib
import tempfile

BACKEND = os.getenv("STORAGE_BACKEND", "local")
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


def put(key: str, data: bytes) -> str:
    """Store bytes, returning the reference to keep on the Document row."""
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
