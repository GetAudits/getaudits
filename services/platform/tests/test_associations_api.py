"""Associations API (feature 002 T19; FR-002-40 to 43; AC-002-21, 22; plan A19)."""

import pytest
from getaudits_shared.ids import new_id
from psycopg import sql

BASE = "/api/platform/associations"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _admin(api, world, tenant: str = "a"):
    return api.as_user(world[tenant], "admin")


def _field(api, world, display_name: str | None = None) -> dict:
    body = {"fieldName": f"field_{new_id()[:8]}", "fieldType": "text"}
    if display_name:
        body["displayName"] = display_name
    res = api.client.post("/api/platform/custom-fields", json=body, headers=_admin(api, world))
    assert res.status_code == 201, res.text
    return res.json()


def _department(api, world) -> str:
    res = api.client.post(
        "/api/platform/departments",
        json={"name": f"Dept {new_id()[:8]}"},
        headers=_admin(api, world),
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _tag_id(db, world) -> str:
    rows = _sql(
        db,
        world["a"]["tenant_id"],
        "SELECT id FROM platform.tags WHERE tenant_id = %s ORDER BY id LIMIT 1",
        (world["a"]["tenant_id"],),
    )
    return rows[0][0]


def _body(world, **over) -> dict:
    return {
        "name": f"Association {new_id()[:8]}",
        "appliesTo": "locations",
        "checklistIds": [new_id()],
        "locationIds": [world["a"]["locations"][0]],
        **over,
    }


def _create(api, world, **over):
    return api.client.post(BASE, json=_body(world, **over), headers=_admin(api, world))


def test_create_logs_activity_and_resolves_names(api, migrated_db, world):
    """FR-002-40, FR-002-41."""
    field = _field(api, world, "Shift")
    department, tag = _department(api, world), _tag_id(migrated_db, world)
    res = _create(
        api,
        world,
        appliesTo="all",
        companyId=world["a"]["companies"][0],
        customFieldIds=[field["id"]],
        checklistDepartmentIds=[department, department],
        checklistTagIds=[tag],
    )
    assert res.status_code == 201, res.text
    item = res.json()
    assert item["appliesTo"] == "all"
    assert item["company"] == {"id": world["a"]["companies"][0], "name": "Company One A"}
    assert item["locations"] == [{"id": world["a"]["locations"][0], "name": "Site One A"}]
    assert item["customFields"] == [{"id": field["id"], "label": "Shift"}]
    assert item["checklistDepartmentIds"] == [department]
    assert item["checklistTagIds"] == [tag]
    assert item["status"] == 1
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'association'"
        " AND entity_id = %s",
        (item["id"],),
    )
    assert [r[0] for r in rows] == ["create"]


def test_association_without_a_checklist_is_refused(api, world):
    """AC-002-21, FR-002-42."""
    res = _create(api, world, checklistIds=[], appliesTo="all", customFieldIds=[])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "checklist_required"
    assert res.json()["error"]["details"] == {"field": "checklistIds"}


def test_scope_needs_its_targets(api, world):
    """FR-002-41, FR-002-42: each scope needs the targets it names."""
    no_locations = _create(api, world, locationIds=[])
    assert no_locations.status_code == 422
    assert no_locations.json()["error"]["code"] == "locations_required"
    no_fields = _create(api, world, appliesTo="custom_fields", locationIds=[])
    assert no_fields.status_code == 422
    assert no_fields.json()["error"]["code"] == "custom_fields_required"
    field = _field(api, world)
    all_without_locations = _create(
        api, world, appliesTo="all", locationIds=[], customFieldIds=[field["id"]]
    )
    assert all_without_locations.json()["error"]["code"] == "locations_required"


def test_duplicate_name_gets_a_number(api, world):
    """AC-002-22."""
    name = f"Kitchen {new_id()[:6]}"
    first = _create(api, world, name=name)
    assert first.status_code == 201
    second = _create(api, world, name=f"  {name.upper()} ")
    assert second.status_code == 201
    assert second.json()["name"] == f"{name.upper()} (2)"
    third = _create(api, world, name=name)
    assert third.json()["name"] == f"{name} (3)"
    # Saving an association under its own name keeps the name.
    item = first.json()
    same = api.client.put(
        f"{BASE}/{item['id']}", json=_body(world, name=name), headers=_admin(api, world)
    )
    assert same.status_code == 200, same.text
    assert same.json()["name"] == name


def test_blank_name_defaults_from_custom_fields(api, world):
    """FR-002-42."""
    shift = _field(api, world, f"Shift {new_id()[:4]}")
    plain = _field(api, world)
    res = _create(
        api,
        world,
        name="",
        appliesTo="custom_fields",
        locationIds=[],
        customFieldIds=[shift["id"], plain["id"]],
    )
    assert res.status_code == 201, res.text
    assert res.json()["name"] == f"{shift['label']}, {plain['label']}"
    unnamed = _create(api, world, name=None)
    assert unnamed.json()["name"].startswith("Association")


def test_locations_must_be_active_and_in_the_company(api, migrated_db, world):
    other = _create(
        api, world, companyId=world["a"]["companies"][0], locationIds=[world["a"]["locations"][1]]
    )
    assert other.status_code == 422
    assert other.json()["error"]["code"] == "invalid_location"
    assert other.json()["error"]["details"]["field"] == "locationIds"
    foreign = _create(api, world, locationIds=[world["b"]["locations"][0]])
    assert foreign.json()["error"]["code"] == "invalid_location"
    unknown_company = _create(api, world, companyId=new_id())
    assert unknown_company.json()["error"]["code"] == "invalid_company"
    lid = new_id()
    tenant = world["a"]["tenant_id"]
    _sql(
        migrated_db,
        tenant,
        "INSERT INTO platform.locations (id, tenant_id, company_id, name, code, time_zone, status)"
        " VALUES (%s, %s, %s, %s, %s, 'UTC', 2)",
        (lid, tenant, world["a"]["companies"][0], "Closed site", f"CLOSED-{lid[:6]}"),
    )
    archived = _create(api, world, locationIds=[lid])
    assert archived.json()["error"]["code"] == "invalid_location"


def test_departments_and_tags_must_be_active(api, world):
    res = _create(api, world, checklistIds=[], checklistDepartmentIds=[new_id()])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_department"
    res = _create(api, world, checklistIds=[], checklistTagIds=[new_id()])
    assert res.json()["error"]["code"] == "invalid_tag"
    assert res.json()["error"]["details"]["field"] == "checklistTagIds"


def test_custom_fields_must_be_active(api, world):
    field = _field(api, world)
    archived = api.client.post(
        f"/api/platform/custom-fields/{field['id']}/archive", headers=_admin(api, world)
    )
    assert archived.status_code == 200
    res = _create(
        api, world, appliesTo="custom_fields", locationIds=[], customFieldIds=[field["id"]]
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "invalid_custom_field"
    missing = _create(
        api, world, appliesTo="custom_fields", locationIds=[], customFieldIds=[new_id()]
    )
    assert missing.json()["error"]["code"] == "invalid_custom_field"


def test_edit_archive_and_restore(api, migrated_db, world):
    tag = _tag_id(migrated_db, world)
    item = _create(api, world).json()
    edited = api.client.put(
        f"{BASE}/{item['id']}",
        json=_body(world, name=item["name"], checklistTagIds=[tag]),
        headers=_admin(api, world),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["checklistTagIds"] == [tag]
    archived = api.client.post(f"{BASE}/{item['id']}/archive", headers=_admin(api, world))
    assert archived.json()["status"] == 2
    locked = api.client.put(
        f"{BASE}/{item['id']}", json=_body(world, name=item["name"]), headers=_admin(api, world)
    )
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "association_archived"
    restored = api.client.post(f"{BASE}/{item['id']}/restore", headers=_admin(api, world))
    assert restored.json()["status"] == 1
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'association'"
        " AND entity_id = %s ORDER BY at",
        (item["id"],),
    )
    assert [r[0] for r in rows] == ["create", "update", "archive", "restore"]


def test_list_filters(api, world):
    """FR-002-40."""
    tag = new_id()[:6]
    field = _field(api, world)
    one = _create(api, world, name=f"Filter {tag} one", companyId=world["a"]["companies"][0]).json()
    two = _create(
        api,
        world,
        name=f"Filter {tag} two",
        appliesTo="all",
        locationIds=[world["a"]["locations"][1]],
        customFieldIds=[field["id"]],
    ).json()
    headers = _admin(api, world)

    def names(**params) -> list[str]:
        res = api.client.get(BASE, params={"search": f"Filter {tag}", **params}, headers=headers)
        assert res.status_code == 200, res.text
        return [i["name"] for i in res.json()["items"]]

    assert names() == [one["name"], two["name"]]
    assert names(companyId=world["a"]["companies"][0]) == [one["name"]]
    assert names(locationId=world["a"]["locations"][1]) == [two["name"]]
    assert names(customFieldId=field["id"]) == [two["name"]]
    assert names(appliesTo="locations") == [one["name"]]
    api.client.post(f"{BASE}/{one['id']}/archive", headers=headers)
    assert names() == [two["name"]]
    assert names(status=2) == [one["name"]]


def test_needs_permission(api, world):
    auditor = api.as_user(world["a"], "auditor")
    assert api.client.get(BASE, headers=auditor).status_code == 403
    res = api.client.post(BASE, json=_body(world), headers=auditor)
    assert res.status_code == 403


def test_other_tenant_cannot_see_or_change(api, world):
    item = _create(api, world).json()
    other = _admin(api, world, "b")
    assert api.client.post(f"{BASE}/{item['id']}/archive", headers=other).status_code == 404
    listed = api.client.get(BASE, params={"search": item["name"]}, headers=other)
    assert listed.json()["items"] == []


def test_filter_by_checklist_reaches_ids_departments_and_tags(api, migrated_db, world):
    """The live list filters by checklist: an association reaches a checklist named in it, or one
    of the checklist's departments or tags (the remote sends them, plan A19)."""
    tag = new_id()[:6]
    checklist, department, catalogue_tag = (
        new_id(),
        _department(api, world),
        _tag_id(migrated_db, world),
    )
    by_id = _create(api, world, name=f"Reach {tag} id", checklistIds=[checklist]).json()
    by_dept = _create(
        api, world, name=f"Reach {tag} dept", checklistIds=[], checklistDepartmentIds=[department]
    ).json()
    by_tag = _create(
        api, world, name=f"Reach {tag} tag", checklistIds=[], checklistTagIds=[catalogue_tag]
    ).json()
    _create(api, world, name=f"Reach {tag} other")
    headers = _admin(api, world)

    def names(**params) -> list[str]:
        res = api.client.get(BASE, params={"search": f"Reach {tag}", **params}, headers=headers)
        assert res.status_code == 200, res.text
        return sorted(i["name"] for i in res.json()["items"])

    assert names(checklistId=checklist) == [by_id["name"]]
    assert names(checklistId=new_id(), checklistDepartmentId=[department]) == [by_dept["name"]]
    assert names(checklistId=new_id(), checklistTagId=[catalogue_tag]) == [by_tag["name"]]
    assert names(
        checklistId=checklist, checklistDepartmentId=[department], checklistTagId=[catalogue_tag]
    ) == sorted([by_id["name"], by_dept["name"], by_tag["name"]])
    bad = api.client.get(BASE, params={"checklistId": "nope"}, headers=headers)
    assert bad.status_code == 422
