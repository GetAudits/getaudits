"""Test data for the audits API: checklist copies as the forms events would deliver them."""

import base64
import gzip
import json
from datetime import timedelta

from getaudits_audits.consumer_app import HANDLERS
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id

from .conftest import NOW

COMPANY, OTHER_COMPANY = "c" * 32, "c1" * 16
LOCATION, OTHER_LOCATION = "3" * 32, "31" * 16
DEPARTMENT = "d" * 32
TAG = "e" * 32
ME, OTHER = "1" * 32, "2" * 32


def pack(content: dict) -> str:
    return base64.b64encode(gzip.compress(json.dumps(content).encode())).decode()


def content(ids: dict[str, str] | None = None) -> tuple[dict, dict[str, str]]:
    """One page, one section: q1 Yes / No / N/A (scored, No fails and asks for a comment), q2 a
    required text shown only when q1 is No, q3 a number from 0 to 10."""
    ids = ids or {k: new_id() for k in ("p", "s", "q1", "yes", "no", "na", "q2", "q3")}
    doc = {
        "scoring": True,
        "pages": [
            {
                "id": ids["p"],
                "title": "Doors",
                "sections": [
                    {
                        "id": ids["s"],
                        "title": "Exits",
                        "questions": [
                            {
                                "id": ids["q1"],
                                "type": "single-choice",
                                "text": "Is the exit clear?",
                                "required": True,
                                "options": [
                                    {"id": ids["yes"], "label": "Yes", "score": 1},
                                    {
                                        "id": ids["no"],
                                        "label": "No",
                                        "score": 0,
                                        "failed": True,
                                        "requireComment": True,
                                    },
                                    {"id": ids["na"], "label": "N/A", "na": True},
                                ],
                            },
                            {
                                "id": ids["q2"],
                                "type": "text",
                                "text": "What blocks it?",
                                "required": True,
                                "condition": {"questionId": ids["q1"], "anyOf": [ids["no"]]},
                            },
                            {
                                "id": ids["q3"],
                                "type": "number",
                                "text": "How many fire doors?",
                                "min": 0,
                                "max": 10,
                            },
                        ],
                    }
                ],
            }
        ],
    }
    return doc, ids


def checklist(
    in_tenant,
    tenant: str,
    *,
    checklist_id: str | None = None,
    version_id: str | None = None,
    number: int = 1,
    doc: dict | None = None,
    name: str = "Fire safety",
    status: str = "active",
    in_use: bool = True,
    departments: list[str] | None = None,
    tags: list[str] | None = None,
    at=NOW - timedelta(days=1),
) -> dict:
    """Deliver a `checklist.changed` event; returns the ids and question ids."""
    cid, vid = checklist_id or new_id(), version_id or new_id()
    body, ids = (doc, {}) if doc is not None else content()
    event = Event(
        id=new_id(),
        kind="checklist.changed",
        tenant_id=tenant,
        at=at,
        producer="forms",
        data={
            "checklist_id": cid,
            "name": name,
            "department_ids": departments if departments is not None else [DEPARTMENT],
            "tag_ids": tags if tags is not None else [TAG],
            "status": status,
            "in_use": in_use,
            "version": {
                "id": vid,
                "number": number,
                "max_score": 1.0,
                "published_at": at.isoformat(),
                "content_gz": pack(body),
            },
        },
    )
    in_tenant(tenant, lambda cur: HANDLERS["checklist.changed"](cur, event))
    return {"id": cid, "version_id": vid, "q": ids, "doc": body}


def start_body(checklist_id: str, **over) -> dict:
    body = {
        "companyId": COMPANY,
        "companyName": "Company One",
        "location": {
            "id": LOCATION,
            "code": "LOC-1",
            "name": "Main street",
            "timeZone": "Europe/London",
        },
        "checklistId": checklist_id,
    }
    body.update(over)
    return body
