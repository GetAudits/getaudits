"""Where media report files live and how photos are fetched (009 T9; plan A8).

The API and the consumer share these settings. Reports go to the private media bucket in AWS,
whose lifecycle rule removes them after 30 days, or to a local folder in local runs. Photos for a
report are fetched through the owner's 5 minute links (https in AWS; relative links served on a
loopback origin locally); anything else, or a failure, leaves the photo out and names it.
"""

from __future__ import annotations

import ipaddress
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from pydantic_settings import BaseSettings, SettingsConfigDict

API_PREFIX = "/api/media"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
FETCH_SECONDS = 10

Fetch = Callable[[str], bytes | None]


class FilesSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    # Private bucket for media report PDFs (AWS; 30 day lifecycle rule).
    media_files_bucket: str | None = None
    # Local runs and tests only: a folder and an HMAC secret (`GETAUDITS_LOCAL_BLOBS_*`).
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None
    # Local runs only: where relative file links from audits and actions are served.
    local_files_origin: str | None = None
    audits_function: str | None = None
    audits_invoke_url: str | None = None
    actions_function: str | None = None
    actions_invoke_url: str | None = None


def store_for(settings: FilesSettings) -> BlobStore | None:
    """The S3 bucket in AWS; a local folder only when one is configured and no bucket is."""
    if settings.media_files_bucket:
        return S3BlobStore(settings.media_files_bucket)
    if settings.local_blobs_dir and settings.local_blobs_secret:
        return LocalBlobStore(
            settings.local_blobs_dir, settings.local_blobs_secret.encode(), prefix=API_PREFIX
        )
    return None


def _loopback(origin: str) -> bool:
    parts = urlsplit(origin)
    if parts.scheme != "http" or not parts.hostname:
        return False
    try:
        return ipaddress.ip_address(parts.hostname).is_loopback
    except ValueError:
        return parts.hostname == "localhost"


def fetcher(local_origin: str | None) -> Fetch:
    """Photo bytes from a short link: https, or a relative link on a loopback origin."""
    origin = local_origin if local_origin and _loopback(local_origin) else None

    def fetch(url: str) -> bytes | None:
        if url.startswith("https://"):
            target = url
        elif url.startswith("/") and origin:
            target = origin.rstrip("/") + url
        else:
            return None
        try:
            # Only https or loopback http, checked above (S310).
            with urllib.request.urlopen(target, timeout=FETCH_SECONDS) as answer:  # noqa: S310
                data = answer.read(MAX_IMAGE_BYTES + 1)
        except (OSError, ValueError):
            # A malformed link (bad port, odd host) leaves that photo out, not the report
            # (CodeAnt on #410).
            return None
        return data if len(data) <= MAX_IMAGE_BYTES else None

    return fetch
