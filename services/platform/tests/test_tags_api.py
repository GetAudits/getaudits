"""Tags API (feature 002 T13; FR-002-33 to 36; AC-002-17, 18; plan A13).

Records keep tag labels as text: `<category>: <tag>`, or `<tag>` alone in "Uncategorised".
"""

import pytest
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb

BASE = "/api/platform"


@pytest.fixture(scope="module")
def world(seed_factory):
    """A tenant pair of this module's own, because these tests change tags on records."""
    return seed_factory()


def _sql(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None


def _admin(api, world):
    return api.as_user(world["a"], "admin")


def _name() -> str:
    return f"N{new_id()[:8]}"


def _category(api, world, name: str | None = None) -> dict:
    res = api.client.post(
        f"{BASE}/tag-categories", json={"name": name or _name()}, headers=_admin(api, world)
    )
    assert res.status_code == 201, res.text
    return res.json()


def _tag(api, world, category_id: str, name: str | None = None) -> dict:
    res = api.client.post(
        f"{BASE}/tags",
        json={"categoryId": category_id, "name": name or _name()},
        headers=_admin(api, world),
    )
    assert res.status_code == 201, res.text
    return res.json()


def _location_tags(db, world, location_id: str) -> list[str]:
    rows = _sql(
        db,
        world["a"]["tenant_id"],
        "SELECT tags FROM platform.locations WHERE id = %s",
        (location_id,),
    )
    return rows[0][0]


def _tag_locations(db, world, label: str) -> None:
    _sql(
        db,
        world["a"]["tenant_id"],
        "UPDATE platform.locations SET tags = array_append(tags, %s) WHERE id = ANY(%s)",
        (label, world["a"]["locations"]),
    )


def _put_user_tags(api, world, who: str, tags: list[str]):
    return api.client.put(
        f"{BASE}/users/{world['a']['users'][who]['id']}",
        json={"tags": tags},
        headers=_admin(api, world),
    )


def test_create_category_and_tag_then_list_with_counts(api, migrated_db, world):
    """FR-002-33, 34."""
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    assert tag["label"] == f"{cat['name']}: {tag['name']}"
    _tag_locations(migrated_db, world, tag["label"])
    res = api.client.get(f"{BASE}/tag-categories", headers=_admin(api, world))
    assert res.status_code == 200, res.text
    listed = {c["id"]: c for c in res.json()}
    got = {t["id"]: t for t in listed[cat["id"]]["tags"]}[tag["id"]]
    assert got["usage"] == {"locations": 2, "users": 0, "departments": 0}


def test_tag_names_are_unique_within_their_category(api, world):
    """FR-002-34."""
    cat = _category(api, world)
    _tag(api, world, cat["id"], "Same")
    res = api.client.post(
        f"{BASE}/tags", json={"categoryId": cat["id"], "name": "Same"}, headers=_admin(api, world)
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "duplicate_name"
    other = _category(api, world)
    _tag(api, world, other["id"], "Same")


def test_names_with_a_colon_are_refused(api, world):
    res = api.client.post(
        f"{BASE}/tag-categories", json={"name": "A: B"}, headers=_admin(api, world)
    )
    assert res.status_code == 422


def test_renaming_a_tag_changes_every_record_and_keeps_the_same_records(api, migrated_db, world):
    """AC-002-18, FR-002-36."""
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    _tag_locations(migrated_db, world, tag["label"])
    assert _put_user_tags(api, world, "auditor", [tag["label"]]).status_code == 200
    tenant = world["a"]["tenant_id"]
    policy_id = new_id()
    _sql(
        migrated_db,
        tenant,
        "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
        " VALUES (%s, %s, %s, 'LITE', %s)",
        (policy_id, tenant, _name(), Jsonb({"locationTags": [tag["label"]], "policies": []})),
    )
    res = api.client.put(
        f"{BASE}/tags/{tag['id']}", json={"name": "Renamed"}, headers=_admin(api, world)
    )
    assert res.status_code == 200, res.text
    new_label = f"{cat['name']}: Renamed"
    assert res.json()["label"] == new_label
    for loc in world["a"]["locations"]:
        tags = _location_tags(migrated_db, world, loc)
        assert new_label in tags
        assert tag["label"] not in tags
    user = api.client.get(
        f"{BASE}/users/{world['a']['users']['auditor']['id']}", headers=_admin(api, world)
    ).json()
    assert user["tags"] == [new_label]
    payload = _sql(
        migrated_db,
        tenant,
        "SELECT policy_payload FROM platform.policies WHERE id = %s",
        (policy_id,),
    )[0][0]
    assert payload["locationTags"] == [new_label]
    logged = _sql(
        migrated_db,
        tenant,
        "SELECT action FROM platform.activity_log WHERE entity_type = 'tag' AND entity_id = %s"
        " ORDER BY at",
        (tag["id"],),
    )
    assert [r[0] for r in logged] == ["create", "update"]


def test_renaming_a_category_rewrites_the_labels_of_its_tags(api, migrated_db, world):
    """FR-002-36."""
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    _tag_locations(migrated_db, world, tag["label"])
    new_name = _name()
    res = api.client.put(
        f"{BASE}/tag-categories/{cat['id']}", json={"name": new_name}, headers=_admin(api, world)
    )
    assert res.status_code == 200, res.text
    label = f"{new_name}: {tag['name']}"
    assert label in _location_tags(migrated_db, world, world["a"]["locations"][0])


def test_an_archived_tag_stays_on_records_but_cannot_be_applied(api, migrated_db, world):
    """AC-002-17, FR-002-35."""
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    assert _put_user_tags(api, world, "multi", [tag["label"]]).status_code == 200
    res = api.client.post(f"{BASE}/tags/{tag['id']}/archive", headers=_admin(api, world))
    assert res.status_code == 200, res.text
    assert res.json()["status"] == 2
    kept = _put_user_tags(api, world, "multi", [tag["label"], "night"])
    assert kept.status_code == 200, kept.text
    assert tag["label"] in kept.json()["tags"]
    refused = _put_user_tags(api, world, "scoped", [tag["label"]])
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "tag_archived"
    restored = api.client.post(f"{BASE}/tags/{tag['id']}/restore", headers=_admin(api, world))
    assert restored.json()["status"] == 1
    assert _put_user_tags(api, world, "scoped", [tag["label"]]).status_code == 200


def test_tags_of_an_archived_category_cannot_be_applied(api, world):
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    res = api.client.post(f"{BASE}/tag-categories/{cat['id']}/archive", headers=_admin(api, world))
    assert res.status_code == 200, res.text
    refused = _put_user_tags(api, world, "scoped", [tag["label"]])
    assert refused.status_code == 422


def test_a_label_not_in_the_catalogue_is_refused(api, world):
    """FR-002-35: tags come from the catalogue; nothing is created by tagging a record."""
    free = f"free-{new_id()[:6]}"
    res = _put_user_tags(api, world, "auditor", [free])
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "unknown_tag"
    cats = api.client.get(f"{BASE}/tag-categories", headers=_admin(api, world)).json()
    labels = [t["label"] for c in cats for t in c["tags"]]
    assert free not in labels


def test_a_save_after_a_rename_cannot_bring_the_old_name_back(api, world):
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    old = tag["label"]
    res = api.client.put(
        f"{BASE}/tags/{tag['id']}", json={"name": "New"}, headers=_admin(api, world)
    )
    assert res.status_code == 200
    stale = _put_user_tags(api, world, "scoped", [old])
    assert stale.status_code == 422
    assert stale.json()["error"]["code"] == "unknown_tag"


def test_tag_labels_lists_what_can_be_applied(api, world):
    cat = _category(api, world)
    live = _tag(api, world, cat["id"])
    gone = _tag(api, world, cat["id"])
    api.client.post(f"{BASE}/tags/{gone['id']}/archive", headers=_admin(api, world))
    res = api.client.get(f"{BASE}/tag-labels", headers=_admin(api, world))
    assert res.status_code == 200, res.text
    assert live["label"] in res.json()
    assert gone["label"] not in res.json()
    assert "demo" in res.json()
    denied = api.client.get(f"{BASE}/tag-labels", headers=api.as_user(world["a"], "auditor"))
    assert denied.status_code == 403


def test_uncategorised_cannot_be_renamed_or_archived(api, world):
    cats = api.client.get(f"{BASE}/tag-categories", headers=_admin(api, world)).json()
    uncategorised = next(c for c in cats if c["name"] == "Uncategorised")
    assert uncategorised["isSystem"] is True
    cid = uncategorised["id"]
    res = api.client.put(
        f"{BASE}/tag-categories/{cid}", json={"name": "Other"}, headers=_admin(api, world)
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "system_record"
    res = api.client.post(f"{BASE}/tag-categories/{cid}/archive", headers=_admin(api, world))
    assert res.status_code == 403


def test_usage_lists_where_a_tag_is_applied(api, migrated_db, world):
    """FR-002-33: clicking a count shows where the tag is applied."""
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    _tag_locations(migrated_db, world, tag["label"])
    _put_user_tags(api, world, "owner", [tag["label"]])
    res = api.client.get(f"{BASE}/tags/{tag['id']}/usage", headers=_admin(api, world))
    assert res.status_code == 200, res.text
    body = res.json()
    assert sorted(x["id"] for x in body["locations"]) == sorted(world["a"]["locations"])
    assert [x["id"] for x in body["users"]] == [world["a"]["users"]["owner"]["id"]]


def test_without_the_tags_feature_changes_are_refused(api, world):
    res = api.client.post(
        f"{BASE}/tag-categories",
        json={"name": _name()},
        headers=api.as_user(world["a"], "auditor"),
    )
    assert res.status_code == 403


def test_another_tenants_tag_is_not_found(api, world):
    cat = _category(api, world)
    tag = _tag(api, world, cat["id"])
    res = api.client.put(
        f"{BASE}/tags/{tag['id']}",
        json={"name": "x"},
        headers=api.as_user(world["b"], "admin"),
    )
    assert res.status_code == 404
