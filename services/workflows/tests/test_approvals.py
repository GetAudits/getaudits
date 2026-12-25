"""Approvals (009 T3; FR-009-03, 05 to 07; BR-009-01, 02; AC-009-01 to 03, 10; plan A4 to A6).

Events come in through the consumer app (its inbox included), decisions through the API, and the
overdue notice through the sweeper app, all against one migrated database. The platform is a
fake internal transport: who is active, their manager and roles.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from getaudits_shared.events import Event
from getaudits_shared.filecheck import TEST_FILE
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalCallError, InternalRefusal
from getaudits_workflows.engine import Subject, best_match, matches, specificity
from getaudits_workflows.internal import Platform

from .conftest import NOW

BASE = "/api/workflows"
CHECKLIST, OTHER_CHECKLIST = "d1" * 16, "d2" * 16
LOC, CO = "a1" * 16, "c1" * 16
SUBMITTER, MANAGER = "50" * 16, "51" * 16
LEAD, R1, R2, OUTSIDER = "61" * 16, "62" * 16, "63" * 16, "64" * 16
ROLE, SUBMITTER_ROLE = "70" * 16, "71" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

PEOPLE = {
    SUBMITTER: ("Sam Submitter", MANAGER, [SUBMITTER_ROLE]),
    MANAGER: ("Mia Manager", None, []),
    LEAD: ("Lee Lead", None, []),
    R1: ("Rae One", None, [ROLE]),
    R2: ("Rob Two", None, [ROLE]),
    OUTSIDER: ("Oli Outsider", None, []),
}


class FakeTransport:
    """The platform's internal `user` and `recipients` operations over PEOPLE."""

    def __init__(self) -> None:
        self.down = False

    async def call(self, op: str, tenant_id: str, **args: Any) -> Any:
        if self.down:
            raise InternalCallError("platform down")
        if op == "user":
            if args["user_id"] not in PEOPLE:
                raise InternalRefusal("not_found", "No such user.")
            name, manager, roles = PEOPLE[args["user_id"]]
            return {"id": args["user_id"], "name": name, "manager_id": manager, "role_ids": roles}
        if op == "recipients":
            users, roles = set(args["users"]), set(args["roles"])
            return [
                {"id": uid, "name": name, "email": None}
                for uid, (name, _, held) in sorted(PEOPLE.items())
                if uid in users or roles & set(held)
            ]
        raise AssertionError(op)


@pytest.fixture(scope="module")
def transport():
    return FakeTransport()


@pytest.fixture(scope="module")
def stack(migrated_db, fake_issuer, transport, tmp_path_factory):
    """The API, consumer and sweeper apps on the migrated database, sharing the fake platform."""
    from fastapi.testclient import TestClient
    from getaudits_shared.access_grant import GrantVerifier, LocalSigner, jwks_of
    from getaudits_shared.auth import TokenVerifier
    from getaudits_shared.blobs import LocalBlobStore
    from getaudits_shared.db import make_pool
    from getaudits_workflows.app import API_PREFIX, create_app
    from getaudits_workflows.consumer_app import create_workflows_consumer_app
    from getaudits_workflows.sweeper_app import create_workflows_sweeper_app

    from .conftest import Api

    platform = Platform(transport)
    signer = LocalSigner.generate()
    store = LocalBlobStore(tmp_path_factory.mktemp("blobs"), b"test-secret", prefix=API_PREFIX)
    app = create_app(
        token_verifier=TokenVerifier(
            fake_issuer.issuer,
            fake_issuer.client_id,
            fake_issuer.jwks_url,
            jwks_fetcher=fake_issuer.jwks,
        ),
        grant_verifier=GrantVerifier("workflows", jwks_fetcher=lambda: jwks_of(signer)),
        pool=make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2),
        clock=lambda: NOW,
        platform=platform,
        blob_store=store,
    )
    consumer = create_workflows_consumer_app(platform, database_url=migrated_db.app_url)
    later = {"now": NOW}
    sweeper = create_workflows_sweeper_app(
        database_url=migrated_db.app_url, clock=lambda: later["now"]
    )
    options = {"backend_options": {"loop_factory": asyncio.SelectorEventLoop}}
    with (
        TestClient(app, raise_server_exceptions=False, **options) as api_client,
        TestClient(consumer, **options) as consumer_client,
        TestClient(sweeper, **options) as sweeper_client,
    ):
        yield {
            "api": Api(api_client, fake_issuer, signer),
            "consumer": consumer_client,
            "sweeper": sweeper_client,
            "later": later,
        }


@pytest.fixture
def tenant():
    return new_id()


def level(**over) -> dict:
    return {"approverUserIds": [LEAD], "dueHours": 24, **over}


def make_workflow(stack, tenant, **over) -> dict:
    body = {
        "name": f"Workflow {new_id()[:6]}",
        "kind": "audit",
        "checklistIds": [CHECKLIST],
        "scoreBelow": 80,
        "levels": [level()],
        **over,
    }
    api = stack["api"]
    res = api.client.post(f"{BASE}/workflows", json=body, headers=api.as_user(tenant))
    assert res.status_code == 201, res.text
    return res.json()


def deliver(stack, tenant, kind: str, data: dict, *, event_id: str | None = None) -> list:
    event = Event(
        id=event_id or new_id(),
        kind=kind,
        tenant_id=tenant,
        at=NOW,
        producer=kind.split(".")[0] + "s",
        data=data,
    )
    res = stack["consumer"].post(
        "/events", json={"Records": [{"messageId": "m1", "body": event.model_dump_json()}]}
    )
    assert res.status_code == 200, res.text
    return res.json()["batchItemFailures"]


def submitted_audit(audit_id: str, pct: float = 70, **over) -> dict:
    return {
        "audit_id": audit_id,
        "report_no": "R-0001",
        "percentage": pct,
        "failed_count": 1,
        "checklist_id": CHECKLIST,
        "company_id": CO,
        "location_id": LOC,
        "department_ids": [],
        "user_id": SUBMITTER,
        "user_name": "Sam Submitter",
        **over,
    }


def as_person(stack, tenant, user_id, approvals=("view", "edit"), **kw) -> dict:
    return stack["api"].as_user(
        tenant, workflows=(), approvals=approvals, user_id=user_id, name=PEOPLE[user_id][0], **kw
    )


def for_record(stack, tenant, kind: str, record_id: str, user=LEAD):
    api = stack["api"]
    return api.client.get(
        f"{BASE}/approvals/record/{kind}/{record_id}", headers=as_person(stack, tenant, user)
    )


def decide(stack, tenant, approval_id, user, **body):
    api = stack["api"]
    return api.client.post(
        f"{BASE}/approvals/{approval_id}/decision",
        json={"decision": "approve", **body},
        headers=as_person(stack, tenant, user),
    )


def events(db_rows, tenant) -> list[tuple[str, dict]]:
    """The tenant's events in the order they were made (the test clock does not move)."""
    rows = db_rows(
        tenant,
        "SELECT kind, data -> 'data' AS data FROM workflows.outbox"
        " WHERE kind <> 'activity.recorded'",
    )
    order = {"started": 0, "level": 1, "overdue": 2}
    return sorted(
        ((r["kind"], r["data"]) for r in rows),
        key=lambda e: (
            e[0] == "approval.decided",
            e[1].get("level", 0),
            order.get(e[1].get("change"), 3),
        ),
    )


def decided(db_rows, tenant) -> list[dict]:
    return [d for k, d in events(db_rows, tenant) if k == "approval.decided"]


# Matching (FR-009-03), without the database.


def _row(**over) -> dict:
    row = {
        "id": new_id(),
        "kind": "audit",
        "company_ids": [],
        "location_ids": [],
        "checklist_ids": [],
        "department_ids": [],
        "submitter_role_ids": [],
        "score_below": None,
        "any_failed": False,
        "priorities": [],
        "action_types": [],
        "updated_at": NOW,
    }
    row.update(over)
    return row


SUBJECT = Subject(
    kind="audit",
    record_id="0" * 32,
    reference="R-1",
    company_id=CO,
    location_id=LOC,
    checklist_id=CHECKLIST,
    department_ids=("e5" * 16,),
    submitted_by=SUBMITTER,
    submitted_by_name="Sam",
    percentage=70.0,
    failed_count=0,
)


def test_conditions_and_scope_all_must_hold():
    assert matches(_row(), SUBJECT, ())
    assert matches(_row(score_below=80), SUBJECT, ())
    assert not matches(_row(score_below=70), SUBJECT, ())  # 70 is not below 70
    assert not matches(_row(any_failed=True), SUBJECT, ())
    assert not matches(_row(checklist_ids=[OTHER_CHECKLIST]), SUBJECT, ())
    assert matches(_row(department_ids=["e5" * 16, "e6" * 16]), SUBJECT, ())
    assert not matches(_row(department_ids=["e6" * 16]), SUBJECT, ())
    assert not matches(_row(submitter_role_ids=[ROLE]), SUBJECT, ())
    assert matches(_row(submitter_role_ids=[ROLE]), SUBJECT, (ROLE,))
    assert not matches(_row(kind="action"), SUBJECT, ())
    action = Subject(**{**SUBJECT.__dict__, "kind": "action", "priority": "HIGH"})
    assert matches(_row(kind="action", priorities=["High"]), action, ())
    assert not matches(_row(kind="action", action_types=["Repair"]), action, ())


def test_the_most_specific_match_wins_then_the_latest():
    everything = _row()
    by_location = _row(location_ids=[LOC])
    by_checklist = _row(checklist_ids=[CHECKLIST])
    both = _row(checklist_ids=[CHECKLIST], location_ids=[LOC])
    assert [specificity(r) for r in (everything, by_location, by_checklist, both)] == [0, 1, 2, 3]
    assert best_match([everything, by_location, by_checklist, both], SUBJECT, ()) is both
    assert best_match([everything, by_location, by_checklist], SUBJECT, ()) is by_checklist
    older, newer = _row(), _row(updated_at=NOW + timedelta(minutes=1))
    assert best_match([newer, older], SUBJECT, ()) is newer
    assert best_match([_row(score_below=50)], SUBJECT, ()) is None


# AC-009-01 to 03 through the consumer and the API.


def test_two_levels_hold_a_low_score_until_both_approve(stack, tenant, db_rows):
    """AC-009-01: 70 is held, 90 is not; level 1 then level 2 (all of a role) approve."""
    make_workflow(
        stack,
        tenant,
        levels=[level(), level(approverUserIds=[], approverRoleIds=[ROLE], mode="all")],
    )
    low, high = new_id(), new_id()
    assert deliver(stack, tenant, "audit.submitted", submitted_audit(low, 70)) == []
    assert deliver(stack, tenant, "audit.submitted", submitted_audit(high, 90)) == []
    assert for_record(stack, tenant, "audit", high).status_code == 404

    got = for_record(stack, tenant, "audit", low).json()
    assert (got["status"], got["level"], got["levels"], got["approverIds"]) == (
        "pending",
        1,
        2,
        [LEAD],
    )
    assert got["canDecide"] is True and got["youApprove"] is True
    api = stack["api"]
    mine = api.client.get(
        f"{BASE}/approvals", params={"approver": "me"}, headers=as_person(stack, tenant, LEAD)
    ).json()
    assert [i["id"] for i in mine["items"]] == [got["id"]]
    assert mine["counts"] == {"all": 1, "audit": 1, "action": 0}

    res = decide(stack, tenant, got["id"], LEAD)
    assert res.status_code == 200, res.text
    assert (res.json()["level"], res.json()["approverIds"]) == (2, [R1, R2])
    res = decide(stack, tenant, got["id"], R1)
    assert (res.json()["status"], res.json()["level"]) == ("pending", 2)
    # R1 has approved this "all" level: no longer offered; R2 still is (CodeAnt on #404).
    assert res.json()["canDecide"] is False
    assert for_record(stack, tenant, "audit", low, user=R2).json()["canDecide"] is True
    assert decide(stack, tenant, got["id"], R1).json()["error"]["code"] == "already_decided"
    res = decide(stack, tenant, got["id"], R2)
    assert res.json()["status"] == "approved", res.text
    steps = res.json()["steps"]
    assert (steps[0]["approverId"], {s["approverId"] for s in steps[1:]}) == (LEAD, {R1, R2})

    sent = events(db_rows, tenant)
    assert [(k, d.get("change") or d.get("outcome")) for k, d in sent] == [
        ("approval.started", "started"),
        ("approval.started", "level"),
        ("approval.decided", "approved"),
    ]
    assert sent[2][1]["user_id"] == R2 and sent[0][1]["approver_ids"] == [LEAD]
    log = db_rows(
        tenant,
        "SELECT action FROM workflows.activity_log WHERE entity_type = 'approval' ORDER BY at, id",
    )
    assert {r["action"] for r in log} >= {"start", "level", "decide", "approve"}


def _upload_signature(stack, tenant, approval_id, user, content=PNG) -> str:
    api = stack["api"]
    res = api.client.post(
        f"{BASE}/approvals/{approval_id}/signature", headers=as_person(stack, tenant, user)
    )
    assert res.status_code == 200, res.text
    form = res.json()
    up = api.client.post(
        form["url"], data=form["fields"], files={"file": ("signature.png", content, "image/png")}
    )
    assert up.status_code == 204, up.text
    return form["key"]


def test_a_level_that_needs_a_signature_refuses_without_one(stack, tenant):
    """AC-009-02: no signature, a foreign key or a missing file are refused; a real one is kept
    and shown in the history."""
    make_workflow(stack, tenant, levels=[level(requireSignature=True)])
    audit = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(audit))
    approval = for_record(stack, tenant, "audit", audit).json()["id"]
    assert decide(stack, tenant, approval, LEAD).json()["error"]["code"] == "signature_required"
    foreign = f"{tenant}/signatures/{approval}/1/{R1}/{new_id()}"
    assert decide(stack, tenant, approval, LEAD, signatureKey=foreign).json()["error"]["code"] == (
        "signature_invalid"
    )
    unsent = f"{tenant}/signatures/{approval}/1/{LEAD}/{new_id()}"
    assert decide(stack, tenant, approval, LEAD, signatureKey=unsent).json()["error"]["code"] == (
        "signature_missing"
    )
    # 026 FR-026-09: an unsafe picture is refused, and is not kept.
    bad = _upload_signature(stack, tenant, approval, LEAD, PNG + TEST_FILE)
    for code in ("unsafe_file", "signature_missing"):
        res = decide(stack, tenant, approval, LEAD, signatureKey=bad)
        assert res.json()["error"]["code"] == code
    key = _upload_signature(stack, tenant, approval, LEAD)
    res = decide(stack, tenant, approval, LEAD, signatureKey=key)
    assert res.status_code == 200, res.text
    step = res.json()["steps"][0]
    assert res.json()["status"] == "approved"
    assert step["signatureUrl"] and "/local-files/" in step["signatureUrl"]


def test_a_rejection_needs_a_comment_and_ends_the_approval(stack, tenant, db_rows):
    """AC-009-03: the reason travels in `approval.decided` for audits to reopen with it."""
    make_workflow(stack, tenant, levels=[level(), level(approverUserIds=[R1])])
    audit = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(audit))
    approval = for_record(stack, tenant, "audit", audit).json()["id"]
    res = decide(stack, tenant, approval, LEAD, decision="reject", comment="   ")
    assert res.json()["error"]["code"] == "comment_required"
    res = decide(stack, tenant, approval, LEAD, decision="reject", comment="Photos missing")
    assert res.status_code == 200, res.text
    assert (res.json()["status"], res.json()["steps"][0]["comment"]) == (
        "rejected",
        "Photos missing",
    )
    [data] = decided(db_rows, tenant)
    assert (data["outcome"], data["comment"], data["record_id"]) == (
        "rejected",
        "Photos missing",
        audit,
    )
    assert decide(stack, tenant, approval, R1).json()["error"]["code"] == "not_pending"


# BR-009-01, BR-009-02 and the record moving on.


def test_the_submitter_never_approves_their_own_submission(stack, tenant, db_rows):
    """A level only the submitter could decide is skipped and says so; the manager level
    resolves through the platform's reporting line."""
    make_workflow(
        stack,
        tenant,
        levels=[
            level(approverUserIds=[SUBMITTER]),
            level(approverUserIds=[SUBMITTER], submitterManager=True),
        ],
    )
    audit = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(audit))
    got = for_record(stack, tenant, "audit", audit, user=MANAGER).json()
    assert (got["level"], got["approverIds"]) == (2, [MANAGER])
    skipped = got["steps"][0]
    assert (skipped["decision"], skipped["comment"]) == (
        "skipped",
        "No approver other than the submitter",
    )
    own = decide(stack, tenant, got["id"], SUBMITTER)
    assert own.json()["error"]["code"] == "own_submission"

    alone = new_id()
    make_workflow(
        stack, tenant, checklistIds=[OTHER_CHECKLIST], levels=[level(approverUserIds=[SUBMITTER])]
    )
    deliver(stack, tenant, "audit.submitted", submitted_audit(alone, checklist_id=OTHER_CHECKLIST))
    assert for_record(stack, tenant, "audit", alone).json()["status"] == "approved"
    assert [d["outcome"] for d in decided(db_rows, tenant)] == ["approved"]


def test_a_running_approval_keeps_its_chain(stack, tenant):
    """BR-009-02: editing the workflow does not change an approval already started."""
    made = make_workflow(stack, tenant)
    audit = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(audit))
    api = stack["api"]
    body = {
        "name": made["name"],
        "kind": "audit",
        "checklistIds": [CHECKLIST],
        "scoreBelow": 80,
        "levels": [level(approverUserIds=[R1]), level(approverUserIds=[R2])],
        "version": made["version"],
    }
    res = api.client.put(f"{BASE}/workflows/{made['id']}", json=body, headers=api.as_user(tenant))
    assert res.status_code == 200, res.text
    got = for_record(stack, tenant, "audit", audit).json()
    assert (got["levels"], got["approverIds"]) == (1, [LEAD])


def test_actions_start_on_review_and_cancel_when_they_leave_it(stack, tenant, db_rows):
    make_workflow(
        stack,
        tenant,
        kind="action",
        checklistIds=[],
        scoreBelow=None,
        priorities=["High"],
    )
    action = new_id()
    data = {
        "action_id": action,
        "number": "A-12",
        "status": "submitted",
        "change": "submitted",
        "priority": "high",
        "action_type": "Repair",
        "company_id": CO,
        "location_id": LOC,
        "checklist_id": None,
        "archived": False,
        "user_id": SUBMITTER,
        "user_name": "Sam Submitter",
    }
    low = {**data, "action_id": new_id(), "priority": "Low"}
    deliver(stack, tenant, "action.changed", data)
    deliver(stack, tenant, "action.changed", low)
    assert for_record(stack, tenant, "action", action).json()["status"] == "pending"
    assert for_record(stack, tenant, "action", low["action_id"]).status_code == 404
    # A comment while in review changes nothing; leaving review cancels.
    deliver(stack, tenant, "action.changed", {**data, "change": "commented"})
    assert for_record(stack, tenant, "action", action).json()["status"] == "pending"
    deliver(stack, tenant, "action.changed", {**data, "change": "reopened", "status": "open"})
    assert for_record(stack, tenant, "action", action).json()["status"] == "cancelled"
    assert [d["outcome"] for d in decided(db_rows, tenant)] == ["cancelled"]


def test_reopen_and_archive_cancel_and_a_redelivery_starts_nothing(stack, tenant, db_rows):
    make_workflow(stack, tenant)
    first, second = new_id(), new_id()
    event_id = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(first), event_id=event_id)
    deliver(stack, tenant, "audit.submitted", submitted_audit(first), event_id=event_id)
    deliver(stack, tenant, "audit.submitted", submitted_audit(first))  # a second submission
    count = db_rows(tenant, "SELECT count(*) AS n FROM workflows.approvals")[0]["n"]
    assert count == 1
    deliver(stack, tenant, "audit.reopened", {"audit_id": first})
    assert for_record(stack, tenant, "audit", first).json()["status"] == "cancelled"

    deliver(stack, tenant, "audit.submitted", submitted_audit(second))
    deliver(stack, tenant, "audit.archived", {"audit_id": second, "archived": False})
    assert for_record(stack, tenant, "audit", second).json()["status"] == "pending"
    deliver(stack, tenant, "audit.archived", {"audit_id": second, "archived": True})
    assert for_record(stack, tenant, "audit", second).json()["status"] == "cancelled"


def test_a_platform_outage_retries_the_event(stack, tenant, transport, db_rows):
    make_workflow(stack, tenant)
    audit = new_id()
    transport.down = True
    try:
        assert deliver(stack, tenant, "audit.submitted", submitted_audit(audit)) == [
            {"itemIdentifier": "m1"}
        ]
    finally:
        transport.down = False
    assert db_rows(tenant, "SELECT count(*) AS n FROM workflows.approvals")[0]["n"] == 0
    assert db_rows(tenant, "SELECT count(*) AS n FROM workflows.inbox")[0]["n"] == 0


def test_an_overdue_level_notifies_once(stack, tenant, db_rows):
    """FR-009-07, plan A6: one `overdue` notice per level, however often the timer runs."""
    make_workflow(stack, tenant, levels=[level(dueHours=2), level(approverUserIds=[R1])])
    audit = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(audit))
    stack["later"]["now"] = NOW + timedelta(hours=1)
    assert stack["sweeper"].post("/events").status_code == 200
    stack["later"]["now"] = NOW + timedelta(hours=3)
    for _ in range(2):
        res = stack["sweeper"].post("/events")
        assert res.status_code == 200, res.text
    overdue = [d for k, d in events(db_rows, tenant) if d.get("change") == "overdue"]
    assert len(overdue) == 1 and overdue[0]["approver_ids"] == [LEAD]
    assert overdue[0]["level"] == 1
    got = for_record(stack, tenant, "audit", audit).json()
    assert got["overdue"] is False  # the API's clock is still NOW
    stack["later"]["now"] = NOW


# Who may see and decide.


def test_permissions_reach_and_tenants(stack, tenant):
    make_workflow(stack, tenant)
    audit = new_id()
    deliver(stack, tenant, "audit.submitted", submitted_audit(audit))
    approval = for_record(stack, tenant, "audit", audit).json()["id"]
    api = stack["api"]

    # Someone who is not an approver: sees it with reach, may not decide it.
    outsider = as_person(stack, tenant, OUTSIDER)
    assert api.client.get(f"{BASE}/approvals/{approval}", headers=outsider).status_code == 200
    assert decide(stack, tenant, approval, OUTSIDER).json()["error"]["code"] == "not_approver"
    listed = api.client.get(
        f"{BASE}/approvals", params={"approver": "none"}, headers=outsider
    ).json()
    assert [i["id"] for i in listed["items"]] == [approval]
    # Limited to another location: neither listed nor readable.
    narrow = as_person(stack, tenant, OUTSIDER, location_ids=["a9" * 16])
    assert api.client.get(f"{BASE}/approvals", headers=narrow).json()["total"] == 0
    res = api.client.get(f"{BASE}/approvals/{approval}", headers=narrow)
    assert res.json()["error"]["code"] == "out_of_scope"
    # The approver sees it even with a narrow grant; view only may not decide.
    lead_narrow = as_person(stack, tenant, LEAD, approvals=("view",), location_ids=["a9" * 16])
    assert api.client.get(f"{BASE}/approvals/{approval}", headers=lead_narrow).status_code == 200
    res = api.client.post(
        f"{BASE}/approvals/{approval}/decision", json={"decision": "approve"}, headers=lead_narrow
    )
    assert res.json()["error"]["code"] == "forbidden"
    no_feature = as_person(stack, tenant, LEAD, approvals=())
    assert api.client.get(f"{BASE}/approvals", headers=no_feature).status_code == 403
    # AC-009-10: another tenant sees nothing.
    other = new_id()
    stranger = as_person(stack, other, LEAD)
    assert api.client.get(f"{BASE}/approvals/{approval}", headers=stranger).status_code == 404
    assert api.client.get(f"{BASE}/approvals", headers=stranger).json()["total"] == 0
    assert for_record(stack, other, "audit", audit).status_code == 404
    assert api.client.get(f"{BASE}/approvals/nope", headers=outsider).status_code == 404


def test_a_checklist_tag_limit_reaches_approvals_of_its_tags(stack, tenant):
    """CodeAnt on #404: a tag-limited capsule sees approvals of audits whose checklist carries
    its tag, not others; workflows name no tags, so it sets none up."""
    make_workflow(stack, tenant)
    tagged, plain = new_id(), new_id()
    tag = "7a" * 16
    deliver(stack, tenant, "audit.submitted", submitted_audit(tagged, tag_ids=[tag]))
    deliver(stack, tenant, "audit.submitted", submitted_audit(plain, tag_ids=["7b" * 16]))
    api = stack["api"]
    by_tag = as_person(stack, tenant, OUTSIDER, checklist_tag_ids=[tag])
    listed = api.client.get(f"{BASE}/approvals", headers=by_tag).json()
    assert [i["recordId"] for i in listed["items"]] == [tagged]
    wf = api.as_user(tenant, checklist_tag_ids=[tag])
    assert api.client.get(f"{BASE}/workflows", headers=wf).json()["total"] == 0
