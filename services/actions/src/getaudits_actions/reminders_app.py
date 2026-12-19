"""Due reminder sweeper (006 T10; plan A13).

An EventBridge rule invokes the sweeper function every 15 minutes; the Lambda Web Adapter posts
the event to /events. Each run sends the `due_soon` and `overdue` reminders that are due
(`reminders.sweep_reminders`). It is never part of the API.

    uvicorn getaudits_actions.reminders_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.sweeper import create_sweeper_app

from getaudits_actions.reminders import sweep_reminders, tenants_with_reminders


def create_reminders_app(**kwargs: Any) -> FastAPI:
    return create_sweeper_app(
        "actions reminders", tenants_with_reminders, sweep_reminders, **kwargs
    )


app = create_reminders_app()
