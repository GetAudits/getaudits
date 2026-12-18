"""Location scope on the server (AC-001-08): L1 entitled, L2 in the same company not."""

import pytest
from getaudits_platform.entitlements import FULL_SCOPE, LOCATION_ACTIONS
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

URL = "/api/platform/locations"


def payload(location_ids: list[str], actions=LOCATION_ACTIONS) -> dict:
    return {
        "entityIds": [],
        "departmentIds": [],
        "locationIds": location_ids,
        "checklistIds": [],
        "flags": {},
        "policies": {
            "feat:locations": {"actionScopes": {a: dict(FULL_SCOPE) for a in actions}},
        },
    }


def add_user(db, tenant_id: str, payloads: list[dict]) -> str:
    """A LITE user holding one custom role per payload. Returns the auth subject."""
    sub = f"scope-{new_id()[:12]}"
    user_id = new_id()
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        conn.execute(
            "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type)"
            " VALUES (%s, %s, %s, 'Scope test', 'LITE')",
            (user_id, tenant_id, sub),
        )
        for body in payloads:
            policy_id, role_id = new_id(), new_id()
            name = f"scope {new_id()[:8]}"
            conn.execute(
                "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
                " VALUES (%s, %s, %s, 'LITE', %s)",
                (policy_id, tenant_id, name, Jsonb(body)),
            )
            conn.execute(
                "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
                " VALUES (%s, %s, %s, 'LITE')",
                (role_id, tenant_id, name),
            )
            conn.execute(
                "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)"
                " VALUES (%s, %s, %s)",
                (tenant_id, role_id, policy_id),
            )
            conn.execute(
                "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
                (tenant_id, user_id, role_id),
            )
    return sub


@pytest.fixture(scope="module")
def scene(api, seed_factory, migrated_db):
    world = seed_factory()
    a = world["a"]
    l1 = a["locations"][0]
    company = a["companies"][0]
    l2 = api.client.post(
        URL,
        json={"name": "Second site", "companyId": company, "timeZone": "Europe/London"},
        headers=api.as_user(a, "admin"),
    ).json()["id"]
    tid = a["tenant_id"]
    return {
        "tenant": tid,
        "company": company,
        "l1": l1,
        "l2": l2,
        "only_l1": add_user(migrated_db, tid, [payload([l1])]),
        "union": add_user(migrated_db, tid, [payload([l1]), payload([l2])]),
        "view_l2_only": add_user(
            migrated_db, tid, [payload([l1]), payload([l2], ("location:portal:view",))]
        ),
    }


def headers(api, scene, who):
    return api.headers(scene[who], scene["tenant"])


def test_list_returns_l1_only(api, scene):
    r = api.client.get(URL, headers=headers(api, scene, "only_l1"))
    assert r.status_code == 200, r.text
    assert [i["id"] for i in r.json()["items"]] == [scene["l1"]]
    assert r.json()["total"] == 1


def test_direct_requests_for_l2_are_out_of_scope(api, scene):
    h = headers(api, scene, "only_l1")
    l2 = f"{URL}/{scene['l2']}"
    r = api.client.get(l2, headers=h)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"
    put = {"name": "x", "companyId": scene["company"], "timeZone": "UTC"}
    r = api.client.put(l2, json=put, headers=h)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"
    r = api.client.post(f"{l2}/archive", headers=h)
    assert r.json()["error"]["code"] == "out_of_scope"
    assert api.client.get(f"{URL}/{scene['l1']}", headers=h).status_code == 200


def test_union_of_two_capsules_grants_both(api, scene):
    h = headers(api, scene, "union")
    ids = {i["id"] for i in api.client.get(URL, headers=h).json()["items"]}
    assert ids == {scene["l1"], scene["l2"]}
    assert api.client.get(f"{URL}/{scene['l2']}", headers=h).status_code == 200


def test_action_and_scope_come_from_the_same_capsule(api, scene):
    h = headers(api, scene, "view_l2_only")
    assert api.client.get(f"{URL}/{scene['l2']}", headers=h).status_code == 200
    put = {"name": "x", "companyId": scene["company"], "timeZone": "UTC"}
    r = api.client.put(f"{URL}/{scene['l2']}", json=put, headers=h)
    assert r.json()["error"]["code"] == "out_of_scope"


def test_location_limited_user_cannot_create_in_the_company(api, scene):
    body = {"name": "New", "companyId": scene["company"], "timeZone": "UTC"}
    r = api.client.post(URL, json=body, headers=headers(api, scene, "only_l1"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"


def test_company_list_is_derived_from_location_scope(api, scene):
    """A capsule naming L1 makes L1's company visible in /me (plan union rule)."""
    me = api.client.get("/api/platform/me", headers=headers(api, scene, "only_l1")).json()
    assert [c["id"] for c in me["companies"]] == [scene["company"]]
