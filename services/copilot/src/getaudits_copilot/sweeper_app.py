"""Copilot sweeper (feature 010 T8; plan A15).

An EventBridge rule invokes the sweeper function once a day; the Lambda Web Adapter posts the
event to /events. Each run removes conversations older than 90 days and the files of expired
conversions (`sweep.py`). It is never part of the API.

    uvicorn getaudits_copilot.sweeper_app:app
        GETAUDITS_DATABASE_URL            the copilot_app connection
        GETAUDITS_UPLOADS_BUCKET          the uploads bucket (AWS), or for a local run
        GETAUDITS_LOCAL_BLOBS_DIR and GETAUDITS_LOCAL_BLOBS_SECRET
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from fastapi import FastAPI
from getaudits_shared.blobs import BlobStore, LocalBlobStore, S3BlobStore
from getaudits_shared.sweeper import create_sweeper_app
from psycopg import AsyncCursor

from getaudits_copilot.app import API_PREFIX
from getaudits_copilot.sweep import sweep_tenant, tenants_with_work


def uploads_from_env() -> BlobStore | None:
    """The same uploads store the API uses (`app.blob_store_for`), from the environment."""
    if bucket := os.environ.get("GETAUDITS_UPLOADS_BUCKET"):
        return S3BlobStore(bucket)
    folder = os.environ.get("GETAUDITS_LOCAL_BLOBS_DIR")
    secret = os.environ.get("GETAUDITS_LOCAL_BLOBS_SECRET")
    if folder and secret:
        return LocalBlobStore(folder, secret.encode(), prefix=API_PREFIX)
    return None


def create_copilot_sweeper_app(store: BlobStore | None, **kwargs: Any) -> FastAPI:
    async def sweep(cur: AsyncCursor, now: datetime) -> int:
        return await sweep_tenant(store, cur, now)

    return create_sweeper_app("copilot", tenants_with_work, sweep, **kwargs)


app = create_copilot_sweeper_app(uploads_from_env())
