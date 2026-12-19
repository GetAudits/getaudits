"""Custom fields API (feature 002 T15; FR-002-37 to 39; AC-002-19, 20)."""

import pytest
from getaudits_shared.ids import new_id
from psycopg import sql

BASE = "/api/platform/custom-fields"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _admin(api, world):
    return api.as_user(world["a"], "admin")


def _fname() -> str:
    return f"field_{new_id()[:8]}"


def _create(api, world, **over):
    body = {"fieldName": _fname(), "fieldType": "text", **over}
    return api.client.post(BASE, json=body, headers=_admin(api, world))


def test_create_text_field_shows_field_name_when_no_display_name(api, migrated_db, world):
    """FR-002-38, AC-002-20."""
    res = _create(api, world, mandatory=True)
    assert res.status_code == 201, res.text
    field = res.json()
    assert field["displayName"] is None
    assert field["label"] == field["fieldName"]
    assert field["mandatory"] is True
    assert field["showInApp"] is True
    assert field["options"] == []
    named = _create(api, world, displayName="Shift lead").json()
    assert named["label"] == "Shift lead"
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'custom_field'"
        " AND entity_id = %s",
        (field["id"],),
    )
    assert [r[0] for r in rows] == ["create"]


def test_duplicate_field_name_is_refused_on_the_field(api, world):
    """AC-002-19."""
    name = _fname()
    assert _create(api, world, fieldName=name).status_code == 201
    dup = _create(api, world, fieldName=name)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_field_name"
    assert dup.json()["error"]["details"] == {"field": "fieldName"}


def test_display_names_may_repeat(api, world):
    """FR-002-39."""
    assert _create(api, world, displayName="Same label").status_code == 201
    assert _create(api, world, displayName="Same label").status_code == 201


def test_choice_fields_need_options_and_defaults_must_fit_the_type(api, world):
    no_options = _create(api, world, fieldType="single_choice")
    assert no_options.status_code == 422
    single = _create(
        api, world, fieldType="single_choice", options=["Red", "Blue"], defaultValue="Blue"
    )
    assert single.status_code == 201, single.text
    assert single.json()["defaultValue"] == "Blue"
    assert (
        _create(
            api, world, fieldType="single_choice", options=["Red"], defaultValue="Green"
        ).status_code
        == 422
    )
    multi = _create(
        api, world, fieldType="multi_choice", options=["A", "B", "C"], defaultValue=["A", "C"]
    )
    assert multi.status_code == 201, multi.text
    assert multi.json()["defaultValue"] == ["A", "C"]
    assert (
        _create(api, world, fieldType="multi_choice", options=["A"], defaultValue=["Z"]).status_code
        == 422
    )
    assert _create(api, world, fieldType="single_choice", options=["A", "A"]).status_code == 422
    assert _create(api, world, fieldType="text", options=["A"]).status_code == 422
    assert _create(api, world, fieldType="number", defaultValue="12.5").status_code == 201
    assert _create(api, world, fieldType="number", defaultValue="twelve").status_code == 422
    assert _create(api, world, fieldType="email", defaultValue="a@example.test").status_code == 201
    assert _create(api, world, fieldType="email", defaultValue="not-an-email").status_code == 422


def test_edit_keeps_the_type_and_archive_restore(api, migrated_db, world):
    field = _create(api, world).json()
    url = f"{BASE}/{field['id']}"
    body = {"fieldName": field["fieldName"] + "_b", "fieldType": "text", "displayName": "Renamed"}
    res = api.client.put(url, json=body, headers=_admin(api, world))
    assert res.status_code == 200, res.text
    assert res.json()["label"] == "Renamed"
    changed = api.client.put(url, json={**body, "fieldType": "number"}, headers=_admin(api, world))
    assert changed.status_code == 422
    assert changed.json()["error"]["code"] == "type_locked"
    assert api.client.post(f"{url}/archive", headers=_admin(api, world)).json()["status"] == 2
    archived_edit = api.client.put(url, json=body, headers=_admin(api, world))
    assert archived_edit.status_code == 409
    assert api.client.post(f"{url}/restore", headers=_admin(api, world)).json()["status"] == 1
    rows = _sql(
        migrated_db,
        world["a"]["tenant_id"],
        "SELECT action FROM platform.activity_log WHERE entity_type = 'custom_field'"
        " AND entity_id = %s ORDER BY at",
        (field["id"],),
    )
    assert [r[0] for r in rows] == ["create", "update", "archive", "restore"]


def test_list_filters(api, world):
    """FR-002-37."""
    tag = new_id()[:6]
    a = _create(api, world, fieldName=f"cf_{tag}_a", fieldType="number", mandatory=True).json()
    b = _create(api, world, fieldName=f"cf_{tag}_b", fieldType="text", showInApp=False).json()
    h = _admin(api, world)

    def ids(**params):
        res = api.client.get(BASE, params={"search": f"cf_{tag}", **params}, headers=h)
        assert res.status_code == 200, res.text
        return {f["id"] for f in res.json()["items"]}

    assert ids() == {a["id"], b["id"]}
    assert ids(fieldType="number") == {a["id"]}
    assert ids(mandatory="true") == {a["id"]}
    assert ids(showInApp="false") == {b["id"]}
    api.client.post(f"{BASE}/{b['id']}/archive", headers=h)
    assert ids() == {a["id"]}
    assert ids(status=2) == {b["id"]}


def test_without_the_feature_or_in_another_tenant(api, world):
    denied = api.client.post(
        BASE,
        json={"fieldName": _fname(), "fieldType": "text"},
        headers=api.as_user(world["a"], "auditor"),
    )
    assert denied.status_code == 403
    field = _create(api, world).json()
    other = api.client.post(
        f"{BASE}/{field['id']}/archive", headers=api.as_user(world["b"], "admin")
    )
    assert other.status_code == 404


def test_rows_name_their_active_associations_and_filter_by_one(api, world):
    """The live Custom Fields list has an Association name filter (002 T20)."""
    headers = _admin(api, world)
    used, unused = _create(api, world).json(), _create(api, world).json()
    tag = new_id()[:6]

    def association(name: str) -> dict:
        res = api.client.post(
            "/api/platform/associations",
            json={
                "name": name,
                "appliesTo": "custom_fields",
                "checklistIds": [new_id()],
                "customFieldIds": [used["id"]],
            },
            headers=headers,
        )
        assert res.status_code == 201, res.text
        return res.json()

    second, first = association(f"Zeta {tag}"), association(f"Alpha {tag}")
    archived = association(f"Old {tag}")
    api.client.post(f"/api/platform/associations/{archived['id']}/archive", headers=headers)

    def row(field_id: str, **params) -> list[dict]:
        res = api.client.get(BASE, params={"size": 100, **params}, headers=headers)
        assert res.status_code == 200, res.text
        return [r for r in res.json()["items"] if r["id"] == field_id]

    assert [a["name"] for a in row(used["id"])[0]["associations"]] == [
        first["name"],
        second["name"],
    ]
    assert row(unused["id"])[0]["associations"] == []
    assert len(row(used["id"], associationId=first["id"])) == 1
    assert row(unused["id"], associationId=first["id"]) == []
    assert api.client.get(BASE, params={"associationId": "x"}, headers=headers).status_code == 422
