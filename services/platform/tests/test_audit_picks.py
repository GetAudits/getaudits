"""Audits access and the start screen reads (005 T4; FR-005-02 to 04, FR-005-31; plan A7, A8).

`feat:audits` is a live row: Full full, Lite edit, Guest read, with the extras `others` and
`reopen`. `GET /audit-picks` serves the start screen's locations, people and checklist
availability rules; `GET /audit-setup` returns the custom fields associations attach to a
checklist and location.
"""

import pytest
from getaudits_platform.entitlements import SYSTEM_GRANTS
from getaudits_platform.features import (
    CATALOGUE,
    SERVICE_DIMENSIONS,
    SERVICE_ROWS,
    actions_for,
    extra_actions,
    tier_violations,
)
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

BASE = "/api/platform"
CREATE = "audit:portal:create"
OTHERS = "audit:portal:others"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _field(db, tenant, name, *, field_type="text", options=(), mandatory=False, status=1):
    fid = new_id()
    _sql(
        db,
        tenant["tenant_id"],
        "INSERT INTO platform.custom_fields (id, tenant_id, field_name, display_name, field_type,"
        " options, mandatory, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            fid,
            tenant["tenant_id"],
            name,
            f"{name} shown",
            field_type,
            Jsonb(list(options)),
            mandatory,
            status,
        ),
    )
    return fid


def _association(
    db,
    tenant,
    *,
    applies_to="all",
    checklists=(),
    departments=(),
    tags=(),
    company=None,
    locations=(),
    fields=(),
    status=1,
):
    aid = new_id()
    _sql(
        db,
        tenant["tenant_id"],
        "INSERT INTO platform.associations (id, tenant_id, name, applies_to, checklist_ids,"
        " checklist_department_ids, checklist_tag_ids, company_id, location_ids,"
        " custom_field_ids, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            aid,
            tenant["tenant_id"],
            f"Assoc {aid[:6]}",
            applies_to,
            list(checklists),
            list(departments),
            list(tags),
            company,
            list(locations),
            list(fields),
            status,
        ),
    )
    return aid


def _picks(api, headers, company_id):
    return api.client.get(f"{BASE}/audit-picks", params={"companyId": company_id}, headers=headers)


def _setup(api, headers, **params):
    return api.client.get(f"{BASE}/audit-setup", params=params, headers=headers)


# Catalogue (A7)


def test_audits_row_is_live_with_the_005_ceilings_and_extras():
    row = next(r for r in CATALOGUE if r.feature == "feat:audits")
    assert not row.coming_soon
    assert (row.entity, row.group) == ("audit", "audits")
    assert row.ceiling == {"FULL": "full", "LITE": "edit", "GUEST": "read"}
    assert set(extra_actions(row)) == {"audit:portal:others", "audit:portal:reopen"}
    assert set(SYSTEM_GRANTS["FULL"]["feat:audits"]) == actions_for(row, "full") | set(
        extra_actions(row)
    )
    assert SYSTEM_GRANTS["LITE"]["feat:audits"] == (
        "audit:portal:create",
        "audit:portal:edit",
        "audit:portal:view",
    )
    assert SYSTEM_GRANTS["GUEST"]["feat:audits"] == ("audit:portal:view",)


def test_tier_ceilings_refuse_reopen_and_archive_below_full():
    lite = {"feat:audits": ["audit:portal:view", "audit:portal:others"]}
    assert tier_violations("LITE", lite) == []
    for action in ("audit:portal:reopen", "audit:portal:archive"):
        assert tier_violations("LITE", {"feat:audits": ["audit:portal:view", action]}) == [
            ("feat:audits", action, "above_licence")
        ]
    guest = {"feat:audits": ["audit:portal:view", "audit:portal:create"]}
    assert tier_violations("GUEST", guest) == [
        ("feat:audits", "audit:portal:create", "above_licence")
    ]


def test_audits_service_gets_its_row_and_the_schedule_dimensions():
    # 009 T21: people seen and group audits travel in the audits grant too.
    assert SERVICE_ROWS["audits"] == ("feat:audits", "feat:people_seen", "feat:group_audits")
    assert SERVICE_DIMENSIONS["audits"] == SERVICE_DIMENSIONS["schedules"]


def test_access_grant_for_audits_carries_the_row(api, world):
    tenant = world["a"]
    res = api.client.get(
        f"{BASE}/me/access-grant",
        params={"service": "audits"},
        headers=api.as_user(tenant, "admin"),
    )
    assert res.status_code == 200, res.text
    assert res.json()["grant"]


# Picks (A8; FR-005-02, FR-005-03)


def test_admin_gets_locations_people_and_rules(api, migrated_db, world):
    tenant = world["a"]
    company = tenant["companies"][0]
    checklist = new_id()
    rule = _association(
        migrated_db,
        tenant,
        applies_to="locations",
        checklists=[checklist],
        company=company,
        locations=[tenant["locations"][0]],
    )
    _association(  # custom fields only: not an availability rule
        migrated_db,
        tenant,
        applies_to="custom_fields",
        checklists=[checklist],
        fields=[_field(migrated_db, tenant, f"f{new_id()[:6]}")],
    )
    _association(  # archived: ignored
        migrated_db,
        tenant,
        applies_to="locations",
        checklists=[new_id()],
        locations=[tenant["locations"][0]],
        status=2,
    )
    res = _picks(api, api.as_user(tenant, "admin"), company)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [p["id"] for p in body["locations"]] == [tenant["locations"][0]]
    assert body["locations"][0]["timeZone"] == "Asia/Kolkata"
    assert {tenant["users"]["admin"]["id"], tenant["users"]["auditor"]["id"]} <= {
        p["id"] for p in body["users"]
    }
    rules = {r["id"]: r for r in body["rules"]}
    assert set(rules) == {rule}
    assert rules[rule] == {
        "id": rule,
        "checklistIds": [checklist],
        "departmentIds": [],
        "tagIds": [],
        "companyId": company,
        "locationIds": [tenant["locations"][0]],
    }


def test_scope_and_others_limit_the_picks(api, world, audits_user):
    tenant = world["a"]
    person = audits_user(
        tenant,
        (CREATE,),
        entity_ids=[tenant["companies"][1]],
        location_ids=[tenant["locations"][1]],
    )
    headers = api.headers(person["sub"], tenant["tenant_id"])
    inside = _picks(api, headers, tenant["companies"][1])
    assert inside.status_code == 200, inside.text
    assert [p["id"] for p in inside.json()["locations"]] == [tenant["locations"][1]]
    assert [p["id"] for p in inside.json()["users"]] == [person["id"]]
    assert _picks(api, headers, tenant["companies"][0]).json()["locations"] == []
    lead = audits_user(tenant, (CREATE, OTHERS))
    res = _picks(api, api.headers(lead["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert tenant["users"]["admin"]["id"] in {p["id"] for p in res.json()["users"]}


def test_picks_refused_without_create(api, world, audits_user):
    tenant = world["a"]
    viewer = audits_user(tenant, ("audit:portal:view",))
    res = _picks(api, api.headers(viewer["sub"], tenant["tenant_id"]), tenant["companies"][0])
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "forbidden"


def test_picks_company_must_be_an_id_and_other_tenants_give_nothing(api, world):
    tenant = world["a"]
    bad = _picks(api, api.as_user(tenant, "admin"), "nope")
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_company"
    other = _picks(api, api.as_user(tenant, "admin"), world["b"]["companies"][0])
    assert other.status_code == 200, other.text
    assert other.json()["locations"] == []


# Setup fields (A8; FR-005-04)


def test_setup_returns_fields_attached_by_checklist_department_or_tag(api, migrated_db, world):
    tenant = world["a"]
    company, location = tenant["companies"][0], tenant["locations"][0]
    checklist, department, tag = new_id(), new_id(), new_id()
    by_id = _field(
        migrated_db,
        tenant,
        "Shift",
        field_type="single_choice",
        options=["Early", "Late"],
        mandatory=True,
    )
    by_dept = _field(migrated_db, tenant, "Manager on duty")
    by_tag = _field(migrated_db, tenant, "Visitors", field_type="number")
    elsewhere = _field(migrated_db, tenant, "Elsewhere")
    archived = _field(migrated_db, tenant, "Old field", status=2)
    _association(
        migrated_db,
        tenant,
        applies_to="custom_fields",
        checklists=[checklist],
        fields=[by_id, archived],
    )
    _association(
        migrated_db,
        tenant,
        applies_to="all",
        departments=[department],
        company=company,
        locations=[location],
        fields=[by_dept],
    )
    _association(
        migrated_db,
        tenant,
        applies_to="custom_fields",
        tags=[tag],
        company=company,
        fields=[by_tag],
    )
    # Another location only, and a locations-only association: neither adds fields here.
    _association(
        migrated_db,
        tenant,
        applies_to="all",
        checklists=[checklist],
        locations=[tenant["locations"][1]],
        fields=[elsewhere],
    )
    _association(
        migrated_db, tenant, applies_to="locations", checklists=[checklist], locations=[location]
    )
    res = _setup(
        api,
        api.as_user(tenant, "admin"),
        checklistId=checklist,
        locationId=location,
        departmentIds=[department],
        tagIds=[tag],
    )
    assert res.status_code == 200, res.text
    fields = {f["id"]: f for f in res.json()["fields"]}
    assert set(fields) == {by_id, by_dept, by_tag}
    assert fields[by_id] == {
        "id": by_id,
        "fieldName": "Shift",
        "displayName": "Shift shown",
        "fieldType": "single_choice",
        "options": ["Early", "Late"],
        "defaultValue": None,
        "mandatory": True,
    }
    # Without the department and tag, only the checklist's own association applies.
    only = _setup(api, api.as_user(tenant, "admin"), checklistId=checklist, locationId=location)
    assert [f["id"] for f in only.json()["fields"]] == [by_id]


def test_setup_needs_a_location_in_scope(api, migrated_db, world, audits_user):
    tenant = world["a"]
    person = audits_user(tenant, (CREATE,), location_ids=[tenant["locations"][1]])
    headers = api.headers(person["sub"], tenant["tenant_id"])
    res = _setup(api, headers, checklistId=new_id(), locationId=tenant["locations"][0])
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "location_not_found"
    ok = _setup(api, headers, checklistId=new_id(), locationId=tenant["locations"][1])
    assert ok.status_code == 200, ok.text
    assert ok.json()["fields"] == []


def test_setup_refused_without_create_and_checks_ids(api, world, audits_user):
    tenant = world["a"]
    viewer = audits_user(tenant, ("audit:portal:view",))
    res = _setup(
        api,
        api.headers(viewer["sub"], tenant["tenant_id"]),
        checklistId=new_id(),
        locationId=tenant["locations"][0],
    )
    assert res.status_code == 403
    bad = _setup(
        api, api.as_user(tenant, "admin"), checklistId="x", locationId=tenant["locations"][0]
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_id"
