"""Building a media report (009 T9; FR-009-12; AC-009-05; plan A8).

The consumer takes `media.report_requested`, reads the chosen items still in the gallery, fetches
their photos through the owners' short links, draws the PDF and stores it under
`<tenant>/reports/<id>`; the report becomes ready. A missing store or an owner that cannot be
reached fails the event so the queue retries it; a report that cannot be drawn is marked failed
with a plain reason. A report not queued any more (made already) is left as it is.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from getaudits_shared.blobs import BlobStore
from getaudits_shared.errors import ApiError
from psycopg import AsyncCursor

from getaudits_media.files import Fetch, FilesSettings, fetcher, store_for
from getaudits_media.owners import Owners, transport_for
from getaudits_media.pdf import Cover, render

log = logging.getLogger("getaudits_media.make")
SOURCES = {"audit": "audits", "action": "actions"}
_COLUMNS = (
    "id, source, kind, file_name, record_title, question_text, answer, comment, failed,"
    " report_no, percentage, action_status, checklist_name, company_name, location_name,"
    " time_zone, audit_date, captured_at, captured_by_name"
)


@dataclass
class Maker:
    owners: Owners
    store: BlobStore | None
    fetch: Fetch
    compress: bool = True

    @classmethod
    def from_settings(cls, settings: FilesSettings | None = None) -> Maker:
        s = settings or FilesSettings()
        return cls(
            owners=Owners(
                {
                    "audits": transport_for(s.audits_function, s.audits_invoke_url),
                    "actions": transport_for(s.actions_function, s.actions_invoke_url),
                }
            ),
            store=store_for(s),
            fetch=fetcher(s.local_files_origin),
        )

    async def _pictures(self, tenant_id: str, items: list[dict]) -> dict[str, bytes | None]:
        photos = [i for i in items if i["kind"] == "photo"]
        links = [await self.owners.link(SOURCES[i["source"]], tenant_id, i["id"]) for i in photos]
        got = await asyncio.gather(
            *(asyncio.to_thread(self.fetch, url) if url else asyncio.sleep(0) for url in links)
        )
        return {i["id"]: data for i, data in zip(photos, got, strict=True)}

    async def make(
        self, cur: AsyncCursor, tenant_id: str, report_id: str, now: datetime
    ) -> dict[str, Any] | None:
        """Make the report's PDF; None when it is not waiting to be made."""
        if self.store is None:
            raise ApiError(503, "storage_unavailable", "The media report store is not configured")
        await cur.execute(
            "SELECT * FROM media.reports WHERE id = %s AND status = 'queued' FOR UPDATE",
            (report_id,),
        )
        report = await cur.fetchone()
        if report is None:
            return None
        await cur.execute(
            f"SELECT {_COLUMNS} FROM media.items"  # noqa: S608
            " WHERE id = ANY(%s) AND removed_at IS NULL",
            (list(report["item_ids"]),),
        )
        found = {r["id"]: r for r in await cur.fetchall()}
        # The order the person chose them in.
        items = [found[i] for i in report["item_ids"] if i in found]
        pictures = await self._pictures(tenant_id, items)
        cover = Cover(
            title=report["title"],
            made_by=report["created_by_name"],
            made_at=report["created_at"],
            filters=[(f["label"], f["value"]) for f in report["filters"]],
            asked=len(report["item_ids"]),
            left_out=len(report["item_ids"]) - len(items),
        )
        try:
            pdf, pages = await asyncio.to_thread(
                render, cover, items, pictures.get, compress=self.compress
            )
        except Exception:
            log.exception("media report %s could not be drawn", report_id)
            await cur.execute(
                "UPDATE media.reports SET status = 'failed', finished_at = %s,"
                " error = 'The report could not be drawn. Make it again or choose other items.'"
                " WHERE id = %s",
                (now, report_id),
            )
            return {"id": report_id, "status": "failed"}
        key = f"{tenant_id}/reports/{report_id}"
        await asyncio.to_thread(self.store.put, key, pdf, "application/pdf")
        await cur.execute(
            "UPDATE media.reports SET status = 'ready', storage_key = %s, size = %s, pages = %s,"
            " item_count = %s, finished_at = %s WHERE id = %s",
            (key, len(pdf), pages, len(items), now, report_id),
        )
        return {"id": report_id, "status": "ready", "pages": pages}
