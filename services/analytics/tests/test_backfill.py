"""Backfill of audits and actions that existed before analytics (007 T15; FR-007-33; plan A15;
AC-007-10).

The audits fake answers `submitted_ids` in pages and `submitted_audit` per id; the actions fake
answers `snapshot` in pages (the real operation sends `action.changed` events, which the consumer
applies; that path is covered in test_consumer)."""

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from getaudits_analytics.backfill import Cursor, backfill_tenant, parse_args
from getaudits_analytics.migrate_app import create_migrate_app
from getaudits_shared.db import make_pool
from getaudits_shared.internal import InternalRefusal

# Tests run with --import-mode=importlib, so the builders of test_consumer are repeated here.
AT = "2027-01-06T12:00:00+00:00"


def hid(n: int) -> str:
    return f"{n:032x}"


def yes_no(qid: int, base: int) -> dict[str, Any]:
    return {
        "id": hid(qid),
        "type": "single-choice",
        "text": f"Question {qid}",
        "options": [
            {"id": hid(base + 1), "label": "Yes", "score": 1},
            {"id": hid(base + 2), "label": "No", "score": 0, "failed": True},
        ],
    }


RAW = {
    "scoring": True,
    "kind": "audit",
    "pages": [
        {
            "id": hid(1),
            "title": "Page",
            "sections": [
                {"id": hid(2), "title": "Kitchen", "questions": [yes_no(10, 100), yes_no(11, 200)]}
            ],
        }
    ],
}


def audit_out(audit_id: str, answers: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": audit_id,
        "reportNo": "AUD-000001",
        "status": "submitted",
        "archived": False,
        "companyId": "a" * 32,
        "companyName": "Company One",
        "location": {"id": "b" * 32, "code": "S1", "name": "Site One", "timeZone": "Asia/Kolkata"},
        "checklistId": "c" * 32,
        "checklistName": "Kitchen check",
        "departmentIds": [],
        "versionId": "d" * 32,
        "versionNumber": 1,
        "occurrenceId": None,
        "auditorId": "1" * 32,
        "auditorName": "Auditor One",
        "auditDate": "2027-01-06",
        "score": 1,
        "maxScore": 2,
        "percentage": 50,
        "rating": None,
        "failedCount": 1,
        "answers": answers,
        "startedAt": AT,
        "submittedAt": AT,
    }


class Audits:
    """`submitted_ids` and `submitted_audit` as the audits internal function answers them."""

    def __init__(self, ids: list[str], gone: tuple[str, ...] = ()) -> None:
        self.ids = sorted(ids)
        self.gone = gone
        self.calls: list[tuple[str, dict]] = []

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        self.calls.append((op, args))
        if op == "submitted_ids":
            after = args.get("after") or ""
            return {"ids": [i for i in self.ids if i > after][: args["limit"]]}
        if op == "submitted_audit":
            audit_id = args["audit_id"]
            if audit_id in self.gone:
                raise InternalRefusal("not_found", "gone")
            answers = {hid(10): {"value": [hid(101)]}, hid(11): {"value": [hid(202)]}}
            return {
                "audit": audit_out(audit_id, answers),
                "tag_ids": [],
                "content": RAW,
                "attachments": [],
            }
        raise AssertionError(op)


class Actions:
    def __init__(self, total: int) -> None:
        self.total = total
        self.calls: list[dict] = []

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        assert op == "snapshot"
        self.calls.append(args)
        start = int(args.get("after") or "0", 16)
        page = list(range(start + 1, min(start + args["limit"], self.total) + 1))
        full = len(page) == args["limit"]
        return {"count": len(page), "next": hid(page[-1]) if full and page else None}


def run(migrated_db, fn):
    async def main():
        pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=1)
        await pool.open()
        try:
            return await fn(pool)
        finally:
            await pool.close()

    return asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)


def ids(n: int, start: int = 1000) -> list[str]:
    return [hid(start + i) for i in range(n)]


def test_backfill_twice_keeps_each_audit_once(migrated_db, db_rows, tenant):
    audits, actions = Audits(ids(5)), Actions(3)
    first = run(migrated_db, lambda p: backfill_tenant(p, tenant, audits, actions, page=2))
    second = run(migrated_db, lambda p: backfill_tenant(p, tenant, audits, actions, page=2))
    assert first == second == {"audits": 5, "skipped": 0, "actions": 3, "next": None}
    rows = db_rows(tenant, "SELECT audit_id, status, percentage FROM analytics.audit_facts")
    assert sorted(r["audit_id"] for r in rows) == ids(5)
    assert {r["status"] for r in rows} == {"submitted"}
    answers = db_rows(tenant, "SELECT count(*) AS n FROM analytics.answer_facts")
    assert answers[0]["n"] == 10  # 2 questions per audit, never doubled
    pages = [a["after"] for op, a in audits.calls if op == "submitted_ids"]
    assert pages == [None, hid(1001), hid(1003), None, hid(1001), hid(1003)]
    assert [c["after"] for c in actions.calls] == [None, hid(2), None, hid(2)]


def test_an_audit_gone_since_the_listing_is_skipped(migrated_db, db_rows, tenant):
    listed = ids(3)
    audits = Audits(listed, gone=(listed[1],))
    result = run(migrated_db, lambda p: backfill_tenant(p, tenant, audits, Actions(0)))
    assert result == {"audits": 2, "skipped": 1, "actions": 0, "next": None}
    rows = db_rows(tenant, "SELECT audit_id FROM analytics.audit_facts ORDER BY audit_id")
    assert [r["audit_id"] for r in rows] == [listed[0], listed[2]]


def test_a_deadline_returns_a_cursor_that_resumes_without_doubling(migrated_db, db_rows, tenant):
    audits, actions = Audits(ids(4)), Actions(3)

    def stop_after_first_page(p):
        return backfill_tenant(p, tenant, audits, actions, page=2, deadline=0.0)

    partial = run(migrated_db, stop_after_first_page)
    assert partial["audits"] == 2
    assert partial["next"] == {"phase": "audits", "after": hid(1001)}
    resumed = Cursor.model_validate(partial["next"])
    done = run(
        migrated_db,
        lambda p: backfill_tenant(p, tenant, audits, actions, page=2, start=resumed),
    )
    assert done["next"] is None
    assert (done["audits"], done["actions"]) == (2, 3)
    rows = db_rows(tenant, "SELECT count(*) AS n FROM analytics.audit_facts")
    assert rows[0]["n"] == 4


def test_a_cursor_can_resume_in_the_actions_phase(migrated_db, tenant):
    audits, actions = Audits(ids(2)), Actions(3)
    start = Cursor(phase="actions", after=hid(2))
    result = run(migrated_db, lambda p: backfill_tenant(p, tenant, audits, actions, start=start))
    assert result == {"audits": 0, "skipped": 0, "actions": 1, "next": None}
    assert audits.calls == []


def test_cursor_and_tenant_are_checked():
    with pytest.raises(ValueError):
        Cursor(phase="audits", after="not-an-id")
    with pytest.raises(ValueError):
        Cursor(phase="other", after=None)
    with pytest.raises(SystemExit):
        parse_args(["--tenant", "ABC"])
    assert parse_args(["--tenant", "a" * 32, "--tenant", "b" * 32]).tenant == ["a" * 32, "b" * 32]


def migrate_client(url: str, audits: Any, actions: Any, app_url: str | None) -> TestClient:
    return TestClient(
        create_migrate_app(
            database_url=url,
            app_password="unused-for-backfill",
            backfill_database_url=app_url,
            audits=audits,
            actions=actions,
        )
    )


def test_migration_function_runs_one_backfill_slice(migrated_db, db_rows, tenant):
    c = migrate_client("postgresql://nobody@127.0.0.1:1/none", Audits(ids(3)), Actions(2), None)
    c_ok = migrate_client(
        "postgresql://nobody@127.0.0.1:1/none", Audits(ids(3)), Actions(2), migrated_db.app_url
    )
    r = c.post("/events", json={"op": "backfill", "tenant_id": tenant})
    assert r.status_code == 500
    assert r.json() == {"status": "failed", "error": "backfill is not configured"}
    bad = c_ok.post("/events", json={"op": "backfill", "tenant_id": "nope"})
    assert bad.status_code == 400
    assert bad.json()["status"] == "failed"
    r = c_ok.post("/events", json={"op": "backfill", "tenant_id": tenant})
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "audits": 3, "skipped": 0, "actions": 2, "next": None}
    rows = db_rows(tenant, "SELECT count(*) AS n FROM analytics.audit_facts")
    assert rows[0]["n"] == 3
