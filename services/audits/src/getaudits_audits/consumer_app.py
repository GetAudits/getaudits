"""Consumer app for the audits consumer function (005 T6; FR-005-29, FR-005-30; plan A4, A6,
A12).

An SQS event source delivers `checklist.changed` from forms and `occurrence.link_refused` from
schedules, each applied once (the shared inbox) in the event's tenant transaction.

`checklist.changed` keeps every published version ever seen (a repeat of a version is stored
once) and the latest state of the checklist; a state older than the one stored is ignored, so
out-of-order delivery never brings back an old name or status. `occurrence.link_refused` clears
the audit's link to the occurrence and records why in the audit's activity log; the audit
carries on unlinked.

    uvicorn getaudits_audits.consumer_app:app     GETAUDITS_DATABASE_URL from the environment
"""

from __future__ import annotations

import base64
import gzip
import json

from getaudits_shared.checklist import Content
from getaudits_shared.consumer import Handler, create_consumer_app
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor
from psycopg.types.json import Jsonb


def unpack(content_gz: str) -> dict:
    """The version's content, checked against the shared checklist model."""
    raw = json.loads(gzip.decompress(base64.b64decode(content_gz)))
    Content.model_validate(raw)
    return raw


async def checklist_changed(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    version = data["version"]
    await cur.execute(
        "INSERT INTO audits.checklist_versions (tenant_id, version_id, checklist_id,"
        " checklist_name, number, content, max_score, published_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (
            event.tenant_id,
            version["id"],
            data["checklist_id"],
            data["name"],
            version["number"],
            Jsonb(unpack(version["content_gz"])),
            version["max_score"],
            version["published_at"],
        ),
    )
    await cur.execute(
        "INSERT INTO audits.checklists (tenant_id, id, name, department_ids, tag_ids, status,"
        " in_use, version_id, event_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, id) DO UPDATE SET name = excluded.name,"
        " department_ids = excluded.department_ids, tag_ids = excluded.tag_ids,"
        " status = excluded.status, in_use = excluded.in_use, version_id = excluded.version_id,"
        " event_at = excluded.event_at, received_at = now()"
        " WHERE audits.checklists.event_at <= excluded.event_at",
        (
            event.tenant_id,
            data["checklist_id"],
            data["name"],
            list(data.get("department_ids", [])),
            list(data.get("tag_ids", [])),
            data["status"],
            bool(data.get("in_use", True)),
            version["id"],
            event.at,
        ),
    )


async def link_refused(cur: AsyncCursor, event: Event) -> None:
    data = event.data
    await cur.execute(
        "UPDATE audits.audits SET occurrence_id = NULL, updated_at = now()"
        " WHERE id = %s AND occurrence_id = %s RETURNING id",
        (data["audit_id"], data["occurrence_id"]),
    )
    if await cur.fetchone() is None:
        return  # already cleared, linked elsewhere, or not an audit here
    await cur.execute(
        "INSERT INTO audits.activity_log (id, tenant_id, user_id, user_name, at, action,"
        " entity_type, entity_id, before, after) VALUES (%s, %s, NULL, NULL, %s,"
        " 'occurrence_link_refused', 'audit', %s, %s, %s)",
        (
            new_id(),
            event.tenant_id,
            event.at,
            data["audit_id"],
            Jsonb({"occurrenceId": data["occurrence_id"]}),
            Jsonb({"occurrenceId": None, "reason": data.get("reason", "")}),
        ),
    )


HANDLERS: dict[str, Handler] = {
    "checklist.changed": checklist_changed,
    "occurrence.link_refused": link_refused,
}

app = create_consumer_app("audits", HANDLERS)
