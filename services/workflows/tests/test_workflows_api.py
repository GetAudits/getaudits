"""Workflow set up (009 T2; FR-009-01, 02; BR-009-02; AC-009-10)."""

import pytest
from getaudits_shared.ids import new_id

BASE = "/api/workflows/workflows"
CO_A, CO_B = "c1" * 16, "c2" * 16
LOC = "a1" * 16
CHECKLIST = "d1" * 16
APPROVER, ROLE = "e1" * 16, "e2" * 16


def level(**over) -> dict:
    return {"approverUserIds": [APPROVER], "dueHours": 24, **over}


def audit_workflow(**over) -> dict:
    return {
        "name": "Low scores",
        "kind": "audit",
        "checklistIds": [CHECKLIST],
        "scoreBelow": 80,
        "levels": [level(), level(approverRoleIds=[ROLE], approverUserIds=[], mode="all")],
        **over,
    }


@pytest.fixture
def tenant():
    return new_id()


def test_create_read_and_list(api, tenant, db_rows):
    h = api.as_user(tenant)
    res = api.client.post(BASE, json=audit_workflow(), headers=h)
    assert res.status_code == 201, res.text
    made = res.json()
    assert (made["name"], made["kind"], made["status"], made["version"]) == (
        "Low scores",
        "audit",
        "active",
        1,
    )
    assert made["scoreBelow"] == 80.0
    assert made["checklistIds"] == [CHECKLIST]
    assert [lv["position"] for lv in made["levels"]] == [1, 2]
    assert made["levels"][1] == {
        "position": 2,
        "approverUserIds": [],
        "approverRoleIds": [ROLE],
        "submitterManager": False,
        "mode": "all",
        "dueHours": 24,
        "requireSignature": False,
    }
    assert (made["pendingCount"], made["createdByName"]) == (0, "Ada Lovelace")
    assert api.client.get(f"{BASE}/{made['id']}", headers=h).json() == made

    action = {
        "name": "High priority",
        "kind": "action",
        "priorities": ["High", "high", "Urgent"],
        "levels": [level(submitterManager=True, approverUserIds=[], requireSignature=True)],
    }
    other = api.client.post(BASE, json=action, headers=h)
    assert other.status_code == 201, other.text
    assert other.json()["priorities"] == ["High", "Urgent"]
    audits = api.client.get(BASE, headers=h).json()
    assert [w["name"] for w in audits["items"]] == ["Low scores"]
    actions = api.client.get(BASE, params={"kind": "action"}, headers=h).json()
    assert [w["name"] for w in actions["items"]] == ["High priority"]
    found = api.client.get(BASE, params={"search": "low"}, headers=h).json()
    assert found["total"] == 1

    [log] = db_rows(
        tenant,
        "SELECT action, user_name, after FROM workflows.activity_log WHERE entity_id = %s",
        (made["id"],),
    )
    assert (log["action"], log["user_name"]) == ("create", "Ada Lovelace")
    assert log["after"]["levels"][0]["approverUserIds"] == [APPROVER]


def test_create_refuses_bad_workflows(api, tenant):
    h = api.as_user(tenant)

    def code(body) -> tuple[int, str]:
        r = api.client.post(BASE, json=body, headers=h)
        return r.status_code, r.json()["error"]["code"]

    assert code(audit_workflow(levels=[]))[0] == 422
    assert code(audit_workflow(levels=[level()] * 6))[0] == 422
    assert code(audit_workflow(levels=[level(approverUserIds=[])]))[0] == 422
    assert code(audit_workflow(levels=[level(dueHours=0)]))[0] == 422
    assert code(audit_workflow(priorities=["High"]))[0] == 422
    assert code(audit_workflow(kind="action"))[0] == 422  # a score condition on actions
    assert code(audit_workflow(scoreBelow=101))[0] == 422
    assert code(audit_workflow(companyIds=["nope"]))[0] == 422
    assert code(audit_workflow(name=" "))[0] == 422
    assert code(audit_workflow(extra=True))[0] == 422
    assert api.client.post(BASE, json=audit_workflow(), headers=h).status_code == 201
    taken = api.client.post(BASE, json=audit_workflow(name=" LOW scores "), headers=h)
    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "name_taken")
    # Another kind may use the name.
    action = {"name": "Low scores", "kind": "action", "levels": [level()]}
    assert api.client.post(BASE, json=action, headers=h).status_code == 201


def test_edit_replaces_the_workflow_and_checks_the_version(api, tenant, db_rows):
    h = api.as_user(tenant)
    made = api.client.post(BASE, json=audit_workflow(), headers=h).json()
    body = audit_workflow(
        name="Very low scores", scoreBelow=50, anyFailed=True, levels=[level()], version=1
    )
    res = api.client.put(f"{BASE}/{made['id']}", json=body, headers=h)
    assert res.status_code == 200, res.text
    edited = res.json()
    assert (edited["name"], edited["version"], len(edited["levels"])) == ("Very low scores", 2, 1)
    assert edited["anyFailed"] is True
    stale = api.client.put(f"{BASE}/{made['id']}", json=body, headers=h)
    assert (stale.status_code, stale.json()["error"]["code"]) == (409, "version_conflict")
    unversioned = api.client.put(f"{BASE}/{made['id']}", json=audit_workflow(), headers=h)
    assert unversioned.json()["error"]["code"] == "version_required"
    kind = {"name": "x", "kind": "action", "levels": [level()], "version": 2}
    assert api.client.put(f"{BASE}/{made['id']}", json=kind, headers=h).json()["error"]["code"] == (
        "kind_fixed"
    )
    logs = db_rows(
        tenant,
        "SELECT action, before, after FROM workflows.activity_log WHERE entity_id = %s"
        " ORDER BY at, action",
        (made["id"],),
    )
    update = next(entry for entry in logs if entry["action"] == "update")
    assert len(update["before"]["levels"]) == 2 and len(update["after"]["levels"]) == 1
    assert (update["before"]["name"], update["after"]["name"]) == ("Low scores", "Very low scores")


def test_archive_and_restore(api, tenant):
    h = api.as_user(tenant)
    made = api.client.post(BASE, json=audit_workflow(), headers=h).json()
    archived = api.client.post(f"{BASE}/{made['id']}/archive", headers=h)
    assert archived.status_code == 200, archived.text
    assert (archived.json()["status"], archived.json()["archivedAt"]) == (
        "archived",
        "2027-01-06T12:00:00Z",
    )
    again = api.client.post(f"{BASE}/{made['id']}/archive", headers=h)
    assert again.json()["error"]["code"] == "already_archived"
    edit = api.client.put(
        f"{BASE}/{made['id']}", json=audit_workflow(version=archived.json()["version"]), headers=h
    )
    assert edit.json()["error"]["code"] == "workflow_archived"
    assert api.client.get(BASE, headers=h).json()["total"] == 0
    listed = api.client.get(BASE, params={"status": "archived"}, headers=h).json()
    assert [w["id"] for w in listed["items"]] == [made["id"]]
    # A new workflow takes the name; restoring the old one is then refused.
    assert api.client.post(BASE, json=audit_workflow(), headers=h).status_code == 201
    clash = api.client.post(f"{BASE}/{made['id']}/restore", headers=h)
    assert (clash.status_code, clash.json()["error"]["code"]) == (409, "name_taken")


def test_permissions_and_reach(api, tenant):
    full = api.as_user(tenant)
    everything = api.client.post(BASE, json=audit_workflow(), headers=full).json()
    for_a = api.client.post(
        BASE, json=audit_workflow(name="Company A", companyIds=[CO_A]), headers=full
    ).json()

    reader = api.as_user(tenant, workflows=("view",))
    assert api.client.get(BASE, headers=reader).json()["total"] == 2
    refused = api.client.post(BASE, json=audit_workflow(name="x"), headers=reader)
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "forbidden")
    approver = api.as_user(tenant, workflows=())
    assert api.client.get(BASE, headers=approver).status_code == 403

    # Limited to company A: sees and edits only workflows inside company A.
    limited = api.as_user(tenant, entity_ids=[CO_A])
    seen = api.client.get(BASE, headers=limited).json()["items"]
    assert [w["id"] for w in seen] == [for_a["id"]]
    hidden = api.client.get(f"{BASE}/{everything['id']}", headers=limited)
    assert (hidden.status_code, hidden.json()["error"]["code"]) == (403, "out_of_scope")
    wide = api.client.post(BASE, json=audit_workflow(name="All"), headers=limited)
    assert wide.json()["error"]["code"] == "out_of_scope"
    other = api.client.post(BASE, json=audit_workflow(name="B", companyIds=[CO_B]), headers=limited)
    assert other.json()["error"]["code"] == "out_of_scope"
    mine = api.client.post(
        BASE,
        json=audit_workflow(name="A only", companyIds=[CO_A], locationIds=[LOC]),
        headers=limited,
    )
    assert mine.status_code == 201, mine.text


def test_another_tenant_sees_nothing(api, tenant):
    """AC-009-10."""
    made = api.client.post(BASE, json=audit_workflow(), headers=api.as_user(tenant)).json()
    stranger = api.as_user(new_id())
    assert api.client.get(BASE, headers=stranger).json()["total"] == 0
    for method, path in (
        ("GET", f"{BASE}/{made['id']}"),
        ("POST", f"{BASE}/{made['id']}/archive"),
        ("POST", f"{BASE}/{made['id']}/restore"),
    ):
        res = api.client.request(method, path, headers=stranger)
        assert res.status_code == 404, (method, path)
    put = api.client.put(f"{BASE}/{made['id']}", json=audit_workflow(version=1), headers=stranger)
    assert put.status_code == 404
    assert api.client.get(f"{BASE}/not-an-id", headers=stranger).status_code == 404


def test_health_and_me(api, tenant):
    assert api.client.get("/api/workflows/health").json() == {"status": "ok"}
    me = api.client.get("/api/workflows/me", headers=api.as_user(tenant)).json()
    assert me == {"userId": "1" * 32, "userName": "Ada Lovelace", "tenantId": tenant}
    assert api.client.get(BASE).status_code == 401


def test_search_matches_underscore_literally(api, tenant):
    """CodeAnt on #404: `_` in a search is a character, not a wildcard."""
    h = api.as_user(tenant)
    for name in ("a_b checks", "axb checks"):
        res = api.client.post(BASE, json=audit_workflow(name=name), headers=h)
        assert res.status_code == 201, res.text
    found = api.client.get(BASE, params={"search": "a_b"}, headers=h).json()
    assert [w["name"] for w in found["items"]] == ["a_b checks"]
