"""Consumer app for the media consumer function (009 T8; FR-009-13; plan A2, A7).

An SQS event source delivers, each applied once (the shared inbox) in the event's tenant
transaction: `media.added` adds or updates a file in the gallery index and `media.removed` takes
it out.

    uvicorn getaudits_media.consumer_app:app
        GETAUDITS_DATABASE_URL            the media_app connection
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.consumer import Handler, create_consumer_app

from getaudits_media import index

HANDLERS: dict[str, Handler] = {
    "media.added": index.apply_added,
    "media.removed": index.apply_removed,
}


def create_media_consumer_app(**kwargs: Any) -> FastAPI:
    return create_consumer_app("media", HANDLERS, **kwargs)


app = create_media_consumer_app()
