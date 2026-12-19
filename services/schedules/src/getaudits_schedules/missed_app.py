"""Missed occurrence sweeper (006 T3; plan A13).

An EventBridge rule invokes the sweeper function every 15 minutes; the Lambda Web Adapter posts
the event to /events. Each run sends `occurrence.changed` (reason `missed`) once per occurrence
that became missed in the last 24 hours (`notices.sweep_missed`). It is never part of the API.

    uvicorn getaudits_schedules.missed_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.sweeper import create_sweeper_app

from getaudits_schedules.notices import sweep_missed, tenants_with_missed


def create_missed_app(**kwargs: Any) -> FastAPI:
    return create_sweeper_app("schedules missed", tenants_with_missed, sweep_missed, **kwargs)


app = create_missed_app()
