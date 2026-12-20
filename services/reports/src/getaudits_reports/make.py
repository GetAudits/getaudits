"""Making and storing a report PDF (006 T20; FR-006-26; plan A16, A17; BR-006-05).

When an audit is submitted the consumer builds its report model (T19), draws the PDF, stores it
under `<tenant>/<audit>/v<version>` in the reports bucket (a local folder in local runs), records
the version, withdraws the versions it replaces and enqueues `report.ready` with a signed link
valid 7 days. Nothing here is guessed: an unreachable audits function or a missing store fails
the event so the queue retries it.
"""

from __future__ import annotations

import asyncio
import ipaddress
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from getaudits_shared import outbox
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from pydantic_settings import BaseSettings, SettingsConfigDict

from getaudits_reports import links
from getaudits_reports.internal import Audits, Platform, Transport, transport_for
from getaudits_reports.model import ReportModel, build_report
from getaudits_reports.pdf import render

PRODUCER = "reports"
API_PREFIX = "/api/reports"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
FETCH_SECONDS = 10

Fetch = Callable[[str], bytes | None]


class FilesSettings(BaseSettings):
    """Where report files live and how links are signed (the API and the consumer share them)."""

    model_config = SettingsConfigDict(env_prefix="GETAUDITS_", extra="ignore")

    # Private bucket for report PDFs and logos (AWS, plan A16).
    report_files_bucket: str | None = None
    # Local runs and tests only: a folder and an HMAC secret (`GETAUDITS_LOCAL_BLOBS_*`).
    local_blobs_dir: str | None = None
    local_blobs_secret: str | None = None
    # HMAC key for 7-day report links (plan A17; Secrets Manager in AWS).
    report_link_key: str | None = None
    # Local runs only: where relative file links from the audits service are served
    # (http on 127.0.0.1), so local PDFs can show photos.
    local_files_origin: str | None = None
    audits_function: str | None = None
    audits_invoke_url: str | None = None
    platform_function: str | None = None
    platform_invoke_url: str | None = None


def store_for(settings: FilesSettings) -> BlobStore | None:
    """The S3 bucket in AWS; a local folder only when one is configured and no bucket is."""
    if settings.report_files_bucket:
        return S3BlobStore(settings.report_files_bucket)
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
    """Photo bytes from the audits service's short links: https links (S3 in AWS), or relative
    local links served on a loopback origin. Anything else, or a failure, is None: the PDF then
    names the photo instead of showing it."""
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
        except OSError:
            return None
        return data if len(data) <= MAX_IMAGE_BYTES else None

    return fetch


@dataclass
class Reporter:
    audits: Transport | None
    platform: Transport | None
    store: BlobStore | None
    link_key: bytes | None
    fetch: Fetch
    compress: bool = True

    @classmethod
    def from_settings(cls, settings: FilesSettings | None = None) -> Reporter:
        s = settings or FilesSettings()
        return cls(
            audits=transport_for(s.audits_function, s.audits_invoke_url),
            platform=transport_for(s.platform_function, s.platform_invoke_url),
            store=store_for(s),
            link_key=s.report_link_key.encode() if s.report_link_key else None,
            fetch=fetcher(s.local_files_origin),
        )

    async def _photos(self, model: ReportModel) -> dict[str, bytes | None]:
        files = {
            f.id: f.url
            for item in [*model.failed, *(i for g in model.answers for i in g.items)]
            for f in item.files
            if f.kind == "photo" and f.url
        }
        got = await asyncio.gather(*(asyncio.to_thread(self.fetch, url) for url in files.values()))
        return dict(zip(files, got, strict=True))

    async def _logos(self, cur: AsyncCursor, model: ReportModel) -> dict[str, bytes]:
        ids = [x.logo_id for x in (model.logos.primary, model.logos.secondary) if x is not None]
        if not ids or self.store is None:
            return {}
        await cur.execute(
            "SELECT id, storage_key FROM reports.logos WHERE id = ANY(%s) AND NOT archived",
            (ids,),
        )
        out: dict[str, bytes] = {}
        for row in await cur.fetchall():
            data = await asyncio.to_thread(self.store.get, row["storage_key"])
            if data:
                out[row["id"]] = data
        return out

    async def make(
        self,
        cur: AsyncCursor,
        tenant_id: str,
        audit_id: str,
        now: datetime,
        *,
        announce: bool = True,
    ) -> dict[str, Any] | None:
        """Make the next report version for a current copy; None when the audit is no longer
        submitted (a later reopen or archive withdraws it). `announce` sends `report.ready`;
        a PDF made again for new settings (T21) is not sent out again."""
        if self.store is None:
            raise ApiError(503, "storage_unavailable", "The report store is not configured")
        await cur.execute("SELECT * FROM reports.audit_results WHERE audit_id = %s", (audit_id,))
        copy = await cur.fetchone()
        if copy is None or copy["withdrawn"]:
            return None
        read = await Audits(self.audits).submitted_audit(tenant_id, audit_id)
        if read is None:
            return None
        place = await Platform(self.platform).place(tenant_id, copy["location_id"])
        model = await build_report(cur, copy, read, place)
        photos = await self._photos(model)
        logos = await self._logos(cur, model)
        pdf = await asyncio.to_thread(
            render,
            model,
            images=lambda f: photos.get(f.id),
            logos=logos,
            compress=self.compress,
        )
        await cur.execute(
            "SELECT coalesce(max(version), 0) + 1 AS next FROM reports.reports WHERE audit_id = %s",
            (audit_id,),
        )
        version = (await cur.fetchone())["next"]
        key = f"{tenant_id}/{audit_id}/v{version}"
        await asyncio.to_thread(self.store.put, key, pdf, "application/pdf")
        await cur.execute(
            "INSERT INTO reports.reports (tenant_id, id, audit_id, version, settings_version,"
            " storage_key, made_at, submitted_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                tenant_id,
                new_id(),
                audit_id,
                version,
                model.settings_version,
                key,
                now,
                copy["submitted_at"],
            ),
        )
        await cur.execute(
            "UPDATE reports.reports SET withdrawn = true WHERE audit_id = %s AND version < %s",
            (audit_id, version),
        )
        link = expires = None
        if self.link_key is not None:
            token, expires_at = links.sign(self.link_key, tenant_id, audit_id, version, now)
            link, expires = f"{API_PREFIX}/files/{token}", expires_at.isoformat()
        data = copy["data"]
        ready = {
            "audit_id": audit_id,
            "version": version,
            "report_no": model.report_no,
            "audit_date": model.header.audit_date.isoformat(),
            "location_code": model.header.location_code,
            "rating_label": model.score.rating_label,
            "checklist_id": copy["checklist_id"],
            "checklist_name": model.header.checklist_name,
            "company_id": copy["company_id"],
            "company_name": model.header.company_name,
            "location_id": copy["location_id"],
            "location_name": model.header.location_name,
            "department_ids": list(copy["department_ids"]),
            "time_zone": model.header.time_zone,
            "percentage": model.score.percentage,
            "rating": model.score.rating,
            "failed_count": model.score.failed_count,
            "auditor_id": copy["auditor_id"],
            "auditor_name": model.header.auditor_name,
            "occurrence_id": data.get("occurrence_id"),
            "link": link,
            "link_expires_at": expires,
        }
        if announce:
            await outbox.enqueue(cur, "reports", "report.ready", ready, producer=PRODUCER, at=now)
        return ready
