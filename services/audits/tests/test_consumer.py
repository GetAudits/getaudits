"""Checklist copies and refused occurrence links from the queue (005 T6; FR-005-29, FR-005-30;
plan A4, A6, A12)."""

import base64
import gzip
import json
from datetime import UTC, date, datetime, timedelta

from getaudits_audits.consumer_app import HANDLERS
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from psycopg.types.json import Jsonb

AT = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
USER = "1" * 32
CONTENT = {"scoring": True, "pages": []}


def pack(content: dict) -> str:
    return base64.b64encode(gzip.compress(json.dumps(content).encode())).decode()


def checklist_event(tenant, checklist, version, *, number=1, at=AT, **state) -> Event:
    data = {
        "checklist_id": checklist,
        "name": state.get("name", "Fire safety"),
        "department_ids": state.get("department_ids", ["d" * 32]),
        "tag_ids": state.get("tag_ids", ["e" * 32]),
        "status": state.get("status", "active"),
        "in_use": state.get("in_use", True),
        "version": {
            "id": version,
            "number": number,
            "max_score": 4.0,
            "published_at": (at - timedelta(minutes=1)).isoformat(),
            "content_gz": pack(state.get("content", CONTENT)),
        },
    }
    return Event(
        id=new_id(), kind="checklist.changed", tenant_id=tenant, at=at, producer="forms", data=data
    )


def handle(in_tenant, ev: Event):
    return in_tenant(ev.tenant_id, lambda cur: HANDLERS[ev.kind](cur, ev))


def test_handlers_cover_the_kinds_audits_consumes():
    assert set(HANDLERS) == {
        "checklist.changed",
        "occurrence.link_refused",
        "approval.started",
        "approval.decided",
    }


def test_checklist_changed_stores_the_state_and_the_version(tenant, in_tenant, db_rows):
    checklist, version = new_id(), new_id()
    handle(in_tenant, checklist_event(tenant, checklist, version))
    [row] = db_rows(tenant, "SELECT * FROM audits.checklists")
    assert (row["id"], row["name"], row["status"], row["in_use"]) == (
        checklist,
        "Fire safety",
        "active",
        True,
    )
    assert row["department_ids"] == ["d" * 32]
    assert row["tag_ids"] == ["e" * 32]
    assert row["version_id"] == version
    [ver] = db_rows(tenant, "SELECT * FROM audits.checklist_versions")
    assert (ver["checklist_id"], ver["number"], float(ver["max_score"])) == (checklist, 1, 4.0)
    assert ver["content"] == CONTENT
    assert ver["checklist_name"] == "Fire safety"


def test_a_repeated_version_is_stored_once_and_every_version_is_kept(tenant, in_tenant, db_rows):
    checklist, first, second = new_id(), new_id(), new_id()
    handle(in_tenant, checklist_event(tenant, checklist, first))
    handle(in_tenant, checklist_event(tenant, checklist, first, name="Fire rounds"))
    later = AT + timedelta(hours=1)
    handle(in_tenant, checklist_event(tenant, checklist, second, number=2, at=later, name="v2"))
    versions = db_rows(
        tenant, "SELECT version_id, number FROM audits.checklist_versions ORDER BY number"
    )
    assert [(v["version_id"], v["number"]) for v in versions] == [(first, 1), (second, 2)]
    # The repeat of version 1 renamed the checklist but kept the version's own copy.
    names = db_rows(tenant, "SELECT checklist_name FROM audits.checklist_versions ORDER BY number")
    assert [n["checklist_name"] for n in names] == ["Fire safety", "v2"]
    [row] = db_rows(tenant, "SELECT name, version_id FROM audits.checklists")
    assert (row["name"], row["version_id"]) == ("v2", second)


def test_an_older_state_never_replaces_a_newer_one(tenant, in_tenant, db_rows):
    checklist, version = new_id(), new_id()
    handle(in_tenant, checklist_event(tenant, checklist, version, status="archived"))
    earlier = AT - timedelta(hours=1)
    handle(in_tenant, checklist_event(tenant, checklist, version, at=earlier, name="Old name"))
    [row] = db_rows(tenant, "SELECT name, status FROM audits.checklists")
    assert (row["name"], row["status"]) == ("Fire safety", "archived")


def test_unpublish_and_archive_are_kept_as_state(tenant, in_tenant, db_rows):
    checklist, version = new_id(), new_id()
    handle(in_tenant, checklist_event(tenant, checklist, version))
    later = AT + timedelta(minutes=5)
    handle(in_tenant, checklist_event(tenant, checklist, version, at=later, in_use=False))
    [row] = db_rows(tenant, "SELECT in_use, status FROM audits.checklists")
    assert (row["in_use"], row["status"]) == (False, "active")


def test_events_from_before_tags_were_sent_still_apply(tenant, in_tenant, db_rows):
    checklist, version = new_id(), new_id()
    ev = checklist_event(tenant, checklist, version)
    del ev.data["tag_ids"]
    handle(in_tenant, ev)
    [row] = db_rows(tenant, "SELECT tag_ids FROM audits.checklists")
    assert row["tag_ids"] == []


def test_content_that_is_not_a_checklist_is_refused_and_nothing_is_stored(
    tenant, in_tenant, db_rows
):
    """A broken message fails, so the queue retries it and then parks it; no half copy."""
    import pytest

    ev = checklist_event(tenant, new_id(), new_id(), content={"sections": []})
    with pytest.raises(ValueError):
        handle(in_tenant, ev)
    assert db_rows(tenant, "SELECT * FROM audits.checklist_versions") == []
    assert db_rows(tenant, "SELECT * FROM audits.checklists") == []


def _audit(in_tenant, tenant, occurrence) -> str:
    checklist, version = new_id(), new_id()
    handle(in_tenant, checklist_event(tenant, checklist, version))
    audit = new_id()

    async def insert(cur):
        await cur.execute(
            "INSERT INTO audits.audits (id, tenant_id, report_no, company_id, company_name,"
            " location_id, location_name, time_zone, checklist_id, checklist_name, version_id,"
            " version_number, occurrence_id, auditor_id, auditor_name, audit_date, started_at,"
            " started_by, setup) VALUES (%s, %s, 'AUD-000001', %s, 'Co', %s, 'Site', 'UTC',"
            " %s, 'Fire safety', %s, 1, %s, %s, 'Ada', %s, %s, %s, %s)",
            (
                audit,
                tenant,
                "c" * 32,
                "3" * 32,
                checklist,
                version,
                occurrence,
                USER,
                date(2027, 1, 6),
                AT,
                USER,
                Jsonb([]),
            ),
        )

    in_tenant(tenant, insert)
    return audit


def refused(tenant, audit, occurrence, reason="skipped") -> Event:
    return Event(
        id=new_id(),
        kind="occurrence.link_refused",
        tenant_id=tenant,
        at=AT,
        producer="schedules",
        data={"audit_id": audit, "occurrence_id": occurrence, "reason": reason},
    )


def test_link_refused_clears_the_link_and_logs_why(tenant, in_tenant, db_rows):
    occurrence = new_id()
    audit = _audit(in_tenant, tenant, occurrence)
    handle(in_tenant, refused(tenant, audit, occurrence, "taken"))
    [row] = db_rows(tenant, "SELECT occurrence_id FROM audits.audits")
    assert row["occurrence_id"] is None
    [log] = db_rows(tenant, "SELECT * FROM audits.activity_log")
    assert (log["action"], log["entity_type"], log["entity_id"]) == (
        "occurrence_link_refused",
        "audit",
        audit,
    )
    assert log["user_id"] is None
    assert log["before"] == {"occurrenceId": occurrence}
    assert log["after"] == {"occurrenceId": None, "reason": "taken"}


def test_link_refused_for_another_occurrence_or_audit_changes_nothing(tenant, in_tenant, db_rows):
    occurrence = new_id()
    audit = _audit(in_tenant, tenant, occurrence)
    handle(in_tenant, refused(tenant, audit, new_id()))
    handle(in_tenant, refused(tenant, new_id(), occurrence))
    [row] = db_rows(tenant, "SELECT occurrence_id FROM audits.audits")
    assert row["occurrence_id"] == occurrence
    assert db_rows(tenant, "SELECT * FROM audits.activity_log") == []
