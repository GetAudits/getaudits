"""Workflows sweeper (009 T3; plan A6; FR-009-07).

An EventBridge rule invokes the sweeper function every 15 minutes; the Lambda Web Adapter posts
the event to /events. Each run tells the approvers of each overdue level once (`sweep.py`). It is
never part of the API.

    uvicorn getaudits_workflows.sweeper_app:app
        GETAUDITS_DATABASE_URL            the workflows_app connection
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from getaudits_shared.sweeper import create_sweeper_app

from getaudits_workflows.sweep import sweep_tenant, tenants_with_overdue


def create_workflows_sweeper_app(**kwargs: Any) -> FastAPI:
    return create_sweeper_app("workflows", tenants_with_overdue, sweep_tenant, **kwargs)


app = create_workflows_sweeper_app()
