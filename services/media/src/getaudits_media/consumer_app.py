"""Consumer app for the media consumer function (009 T8, T9; FR-009-12, 13; plan A2, A7, A8).

An SQS event source delivers, each applied once (the shared inbox) in the event's tenant
transaction:

- `media.added` adds or updates a file in the gallery index and `media.removed` takes it out;
- `media.report_requested` makes the media report's PDF.

    uvicorn getaudits_media.consumer_app:app
        GETAUDITS_DATABASE_URL            the media_app connection
        GETAUDITS_MEDIA_FILES_BUCKET      where report PDFs go (AWS), or GETAUDITS_LOCAL_BLOBS_*
        GETAUDITS_AUDITS_FUNCTION         audits internal function (AWS), or *_INVOKE_URL locally
        GETAUDITS_ACTIONS_FUNCTION        actions internal function (AWS), or *_INVOKE_URL locally
        GETAUDITS_LOCAL_FILES_ORIGIN      local runs: where relative file links are served
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from psycopg import AsyncCursor

from getaudits_media import index
from getaudits_media.make import Maker


def make_handlers(maker: Maker) -> dict[str, Handler]:
    async def report_requested(cur: AsyncCursor, event: Event) -> None:
        await maker.make(cur, event.tenant_id, str(event.data["report_id"]), event.at)

    return {
        "media.added": index.apply_added,
        "media.removed": index.apply_removed,
        "media.report_requested": report_requested,
    }


def create_media_consumer_app(maker: Maker | None = None, **kwargs: Any) -> FastAPI:
    return create_consumer_app("media", make_handlers(maker or Maker.from_settings()), **kwargs)


app = create_media_consumer_app()
