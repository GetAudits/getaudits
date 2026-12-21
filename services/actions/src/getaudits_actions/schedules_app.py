"""Action schedule sweeper (009 T23; FR-009-30; plan A14).

An EventBridge rule invokes the sweeper function every 15 minutes; the Lambda Web Adapter posts
the event to /events. Each run raises the task actions of active schedules that are due from
today to their lead days ahead (`scheduling.make_sweep`), once per schedule and due date. It is
never part of the API.

    uvicorn getaudits_actions.schedules_app:app     GETAUDITS_DATABASE_URL and the platform
                                                    function or invoke URL from the environment
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.sweeper import create_sweeper_app

from getaudits_actions.platform import Platform, Transport, transport_from_env
from getaudits_actions.scheduling import make_sweep, tenants_with_schedules


def create_schedules_app(transport: Transport | None, **kwargs: Any) -> FastAPI:
    return create_sweeper_app(
        "action schedules", tenants_with_schedules, make_sweep(Platform(transport)), **kwargs
    )


app = create_schedules_app(transport_from_env())
