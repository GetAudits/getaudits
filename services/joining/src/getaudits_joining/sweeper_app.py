"""The daily reminder job (feature 033 T2; FR-033-09). An EventBridge rule invokes it; the Lambda
Web Adapter posts the event to /events. It is never part of the API.

    uvicorn getaudits_joining.sweeper_app:app   GETAUDITS_DATABASE_URL, GETAUDITS_JOINING_LINK_KEY,
        GETAUDITS_PUBLIC_ORIGIN and GETAUDITS_SES_SENDER (or GETAUDITS_MAIL_FILE locally)
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI
from getaudits_shared.mail import transport_from_env
from getaudits_shared.sweeper import create_sweeper_app

from getaudits_joining.access import Tools
from getaudits_joining.links import Links
from getaudits_joining.remind import make_sweep, tenants_to_remind


def create_joining_sweeper_app(tools: Tools | None = None, **kwargs: Any) -> FastAPI:
    if tools is None:
        links = Links(
            os.environ["GETAUDITS_JOINING_LINK_KEY"], os.environ["GETAUDITS_PUBLIC_ORIGIN"]
        )
        tools = Tools(links, transport_from_env())
    return create_sweeper_app("joining", tenants_to_remind, make_sweep(tools), **kwargs)
