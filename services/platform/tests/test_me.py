"""`GET /api/platform/me` (FR-001-11, AC-001-02)."""

from getaudits_platform.entitlements import COMPANY_ACTIONS, LOCATION_ACTIONS
from getaudits_platform.features import CONFIGURATION_ROWS

URL = "/api/platform/me"
CAPSULE_KEYS = {
    "policyId",
    "policyName",
    "entityIds",
    "departmentIds",
    "locationIds",
    "checklistIds",
    "flags",
}
SCOPE_KEYS = {"hierarchyPaths", "tags", "exactEntityIds", "departments"}


def me(api, tenant, kind):
    r = api.client.get(URL, headers=api.as_user(tenant, kind))
    assert r.status_code == 200, r.text
    return r.json()


def test_admin_sees_user_tenant_all_companies_and_full_grants(api, seeded):
    a = seeded["a"]
    body = me(api, a, "admin")
    assert set(body) == {
        "user",
        "tenant",
        "companies",
        "entitlement",
        "getStarted",
        "governance",
        "announcements",
        "billing",
    }
    user = body["user"]
    assert user["id"] == a["users"]["admin"]["id"]
    assert user["licenseType"] == "FULL"
    assert user["roleNames"] == ["Admin"]
    assert user["roleIds"] == [a["roles"]["Admin"]]
    assert user["hierarchyNodeId"] == a["root_node"]
    assert set(user) == {
        "id",
        "name",
        "email",
        "phone",
        "licenseType",
        "roleIds",
        "roleNames",
        "tags",
        "hierarchyNodeId",
        "isOwner",
        "mobileVerified",
        "mustChangePassword",
        "secondStepOn",
        "secondStepRequired",
    }
    assert body["tenant"] == {"id": a["tenant_id"], "name": "Demo tenant A", "code": a["code"]}
    assert sorted(c["id"] for c in body["companies"]) == sorted(a["companies"])
    assert set(body["companies"][0]) == {"id", "name", "code"}

    ent = body["entitlement"]
    assert set(ent) == {"policyCapsules", "policies", "flags", "actionPlanLimit", "userFlags"}
    [capsule] = ent["policyCapsules"]
    assert set(capsule) == CAPSULE_KEYS
    assert capsule["policyName"] == "Admin"
    assert capsule["entityIds"] == capsule["locationIds"] == capsule["departmentIds"] == []
    # Feature 002: the system FULL policy grants every configuration row (plan A5); feature 003
    # adds the checklists row (003 plan A9), feature 004 the schedules row (004 plan A5) and
    # feature 005 the audits row (005 plan A7), feature 006 actions, reports and notification
    # settings (006 FR-006-44).
    assert set(ent["policies"]) == {row.feature for row in CONFIGURATION_ROWS} | {
        "feat:checklists",
        "feat:schedules",
        "feat:audits",
        "feat:actions",
        "feat:action_settings",
        "feat:reports",
        "feat:distribution",
        "feat:notifications_admin",
        "feat:analytics",  # 007 FR-007-39
        "feat:workflows",  # 009 T1
        "feat:approvals",
        "feat:media",  # 009 T8
        "feat:people_seen",  # 009 T21
        "feat:group_audits",
        "feat:action_schedules",  # 009 T23
        # 010: feat:copilot is granted (T1) but left out while AI is off, as for a new tenant (T9).
    }
    assert ent["flags"] == {"ai": False}
    company_scopes = ent["policies"]["feat:companies"]["actionScopes"]
    assert set(company_scopes) == set(COMPANY_ACTIONS)
    assert set(ent["policies"]["feat:locations"]["actionScopes"]) == set(LOCATION_ACTIONS)
    scope = company_scopes["company:portal:view"]
    assert set(scope) == SCOPE_KEYS
    assert scope["hierarchyPaths"] == ["*"]


def test_auditor_has_no_configuration_actions(api, seeded):
    body = me(api, seeded["a"], "auditor")
    assert body["user"]["licenseType"] == "LITE"
    assert body["user"]["roleNames"] == ["Auditor"]
    # Lite reads checklists to run audits (003 plan A9) and its own scheduled occurrences (004
    # plan A5), runs its own audits (005 plan A7), works actions and reads reports (006
    # FR-006-44), and nothing in configuration.
    assert set(body["entitlement"]["policies"]) == {
        "feat:checklists",
        "feat:schedules",
        "feat:audits",
        "feat:actions",
        "feat:reports",
        "feat:analytics",  # 007 FR-007-39: Lite reads analytics
        "feat:approvals",  # 009 T1: Lite approvers decide
        "feat:media",  # 009 T8: Lite browses the gallery
        "feat:action_schedules",  # 009 T23: Lite reads action schedules
        # 010 T1: Lite asks Copilot, once AI is on (T9; it is off for a new tenant).
    }
    assert set(body["entitlement"]["policies"]["feat:audits"]["actionScopes"]) == {
        "audit:portal:view",
        "audit:portal:create",
        "audit:portal:edit",
    }
    assert set(body["entitlement"]["policies"]["feat:schedules"]["actionScopes"]) == {
        "schedule:portal:view"
    }
    assert set(body["entitlement"]["policies"]["feat:checklists"]["actionScopes"]) == {
        "checklist:portal:view"
    }
    [capsule] = body["entitlement"]["policyCapsules"]
    assert capsule["policyName"] == "Auditor"
    # Empty scopes mean no restriction (A6), so the company list is complete.
    assert len(body["companies"]) == 2


def test_two_role_user_gets_the_union(api, seeded):
    a = seeded["a"]
    body = me(api, a, "multi")
    assert body["user"]["roleNames"] == ["Auditor", "Company One editor"]
    names = sorted(c["policyName"] for c in body["entitlement"]["policyCapsules"])
    assert names == ["Auditor", "Company One editor"]
    policies = body["entitlement"]["policies"]
    assert set(policies["feat:companies"]["actionScopes"]) == {
        "company:portal:view",
        "company:portal:edit",
    }
    assert set(policies["feat:locations"]["actionScopes"]) == {"location:portal:view"}
    # The Auditor capsule has no scope limit, so the union still covers both companies.
    assert len(body["companies"]) == 2


def test_scoped_user_sees_only_the_entitled_company(api, seeded):
    a = seeded["a"]
    body = me(api, a, "scoped")
    assert [c["id"] for c in body["companies"]] == [a["companies"][0]]
    [capsule] = body["entitlement"]["policyCapsules"]
    assert capsule["entityIds"] == [a["companies"][0]]


def test_other_tenant_users_see_only_their_tenant(api, seeded):
    a, b = seeded["a"], seeded["b"]
    body = me(api, b, "admin")
    assert body["tenant"]["id"] == b["tenant_id"]
    assert not {c["id"] for c in body["companies"]} & set(a["companies"])


def test_token_for_a_user_of_another_tenant_is_refused(api, seeded):
    a, b = seeded["a"], seeded["b"]
    headers = api.headers(a["users"]["admin"]["sub"], b["tenant_id"])
    r = api.client.get(URL, headers=headers)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "unknown_user"


def test_missing_tenant_claim_is_401(api, seeded):
    token = api.issuer.mint(seeded["a"]["users"]["admin"]["sub"], None)
    r = api.client.get(URL, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_tenant"


def test_no_token_is_401(api):
    r = api.client.get(URL)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_token"
