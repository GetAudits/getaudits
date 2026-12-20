"""Access grants, keys and lookups (003 T2; FR-003-40 to 42; plan ADR-005, A2, A5, A6, A9)."""

import pytest
from getaudits_shared.access_grant import GrantVerifier, jwks_of
from getaudits_shared.auth import Claims
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

BASE = "/api/platform"
VIEW = "checklist:portal:view"
FULL_ACTIONS = sorted(f"checklist:portal:{v}" for v in ("view", "create", "edit", "archive"))


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _claims(world, kind: str) -> Claims:
    return Claims(
        sub=world["a"]["users"][kind]["sub"],
        tenant_id=world["a"]["tenant_id"],
        token_use="access",
        exp=0,
    )


def _grant(api, world, kind: str, service: str = "forms"):
    return api.client.get(
        f"{BASE}/me/access-grant",
        params={"service": service},
        headers=api.as_user(world["a"], kind),
    )


def _verify(api, world, kind: str, token: str):
    verifier = GrantVerifier("forms", jwks_fetcher=lambda: jwks_of(api.grant_signer))
    return verifier.verify(token, _claims(world, kind))


def test_admin_grant_carries_checklists_at_full_and_nothing_else(api, world):
    res = _grant(api, world, "admin")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["expiresAt"]
    grant = _verify(api, world, "admin", body["grant"])
    assert grant.service == "forms"
    assert grant.user_id == world["a"]["users"]["admin"]["id"]
    assert grant.licence == "FULL"
    features = {f for c in grant.capsules for f in c.grants}
    assert features == {"feat:checklists"}
    assert sorted({a for c in grant.capsules for a in c.grants["feat:checklists"]}) == FULL_ACTIONS


def test_auditor_reads_checklists(api, world):
    grant = _verify(api, world, "auditor", _grant(api, world, "auditor").json()["grant"])
    assert {a for c in grant.capsules for a in c.grants.get("feat:checklists", [])} == {VIEW}


def test_owner_is_marked(api, world):
    grant = _verify(api, world, "owner", _grant(api, world, "owner").json()["grant"])
    assert grant.owner is True


def test_workflows_grant_carries_the_009_rows(api, world):
    """009 T1: the workflows service gets the workflow and approval rows."""
    verifier = GrantVerifier("workflows", jwks_fetcher=lambda: jwks_of(api.grant_signer))
    res = _grant(api, world, "admin", service="workflows")
    assert res.status_code == 200, res.text
    grant = verifier.verify(res.json()["grant"], _claims(world, "admin"))
    held = {f: set(a) for c in grant.capsules for f, a in c.grants.items()}
    assert set(held) == {"feat:workflows", "feat:approvals"}
    assert "workflow:portal:archive" in held["feat:workflows"]
    assert "approval:portal:edit" in held["feat:approvals"]


def test_unknown_service_is_refused(api, world):
    res = _grant(api, world, "admin", service="billing")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "unknown_service"


def test_checklist_scope_travels_in_the_grant(api, world, migrated_db):
    """A set limited to one checklist gives a grant limited to it (AC-003-07 at the source)."""
    tenant = world["a"]["tenant_id"]
    checklist, policy, role = new_id(), new_id(), new_id()
    department, tag = new_id(), new_id()
    payload = {
        "checklistIds": [checklist],
        "departmentIds": [department],
        "checklistTagIds": [tag],
        "policies": {"feat:checklists": {"actionScopes": {VIEW: {}}}},
    }
    with migrated_db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant)))
        conn.execute(
            "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
            " VALUES (%s, %s, %s, 'LITE', %s)",
            (policy, tenant, f"Limited {policy[:6]}", Jsonb(payload)),
        )
        conn.execute(
            "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
            " VALUES (%s, %s, %s, 'LITE')",
            (role, tenant, f"Limited {role[:6]}"),
        )
        conn.execute(
            "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)"
            " VALUES (%s, %s, %s)",
            (tenant, role, policy),
        )
        conn.execute(
            "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
            (tenant, world["a"]["users"]["scoped"]["id"], role),
        )
    grant = _verify(api, world, "scoped", _grant(api, world, "scoped").json()["grant"])
    scoped = [c for c in grant.capsules if c.policy_id == policy]
    assert [c.checklist_ids for c in scoped] == [[checklist]]
    assert scoped[0].department_ids == [department]
    assert scoped[0].checklist_tag_ids == [tag]
    assert scoped[0].grants == {"feat:checklists": [VIEW]}


def test_access_keys_are_public(api):
    res = api.client.get(f"{BASE}/access-keys.json")
    assert res.status_code == 200
    keys = res.json()["keys"]
    assert keys[0]["kid"] == api.grant_signer.kid
    assert keys[0]["alg"] == "ES256"
    assert "d" not in keys[0]  # never the private part


def test_lookups_for_any_active_user(api, world):
    admin = api.as_user(world["a"], "admin")
    cat = api.client.post(
        f"{BASE}/tag-categories", json={"name": f"C{new_id()[:6]}"}, headers=admin
    )
    assert cat.status_code == 201, cat.text
    tag = api.client.post(
        f"{BASE}/tags", json={"categoryId": cat.json()["id"], "name": "Night"}, headers=admin
    )
    assert tag.status_code == 201, tag.text
    dept = api.client.post(f"{BASE}/departments", json={"name": f"D{new_id()[:6]}"}, headers=admin)
    assert dept.status_code == 201, dept.text
    res = api.client.get(
        f"{BASE}/lookups",
        params={"kinds": "tags,departments"},
        headers=api.as_user(world["a"], "auditor"),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert {"id": tag.json()["id"], "name": "Night", "categoryName": cat.json()["name"]} in [
        {k: t[k] for k in ("id", "name", "categoryName")} for t in body["tags"]
    ]
    assert dept.json()["id"] in [d["id"] for d in body["departments"]]


def test_lookups_refuse_unknown_kinds(api, world):
    res = api.client.get(
        f"{BASE}/lookups", params={"kinds": "users"}, headers=api.as_user(world["a"], "admin")
    )
    assert res.status_code == 422


def test_lookups_stay_in_the_tenant(api, world):
    admin_b = api.as_user(world["b"], "admin")
    dept = api.client.post(
        f"{BASE}/departments", json={"name": f"D{new_id()[:6]}"}, headers=admin_b
    )
    assert dept.status_code == 201, dept.text
    res = api.client.get(
        f"{BASE}/lookups", params={"kinds": "departments"}, headers=api.as_user(world["a"], "admin")
    )
    assert dept.json()["id"] not in [d["id"] for d in res.json()["departments"]]
