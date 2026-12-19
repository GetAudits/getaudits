"""Bulk actions, favourites, field types and module reads (003 T9; FR-003-04, 12, 15, 20, 35;
AC-003-09, 11)."""

import uuid

from getaudits_forms.access import ARCHIVE, CREATE, EDIT, VIEW
from getaudits_forms.app import API_PREFIX

URL = f"{API_PREFIX}/checklists"
FAV = f"{API_PREFIX}/favourites"
DEPT = "d" * 32


def hexid() -> str:
    return uuid.uuid4().hex


def yes_no(text="Is the floor clean?") -> dict:
    return {
        "id": hexid(),
        "type": "single-choice",
        "text": text,
        "options": [
            {"id": hexid(), "label": "Yes", "colour": "green", "score": 1},
            {"id": hexid(), "label": "No", "colour": "red", "score": 0, "failed": True},
        ],
    }


def create(api, tenant, name, question=True) -> str:
    h = api.as_user(tenant)
    cid = api.client.post(URL, json={"name": name}, headers=h).json()["id"]
    if question:
        d = api.client.get(f"{URL}/{cid}/draft", headers=h).json()
        d["content"]["pages"][0]["sections"][0]["questions"] = [yes_no()]
        r = api.client.put(
            f"{URL}/{cid}/draft",
            json={"revision": d["revision"], "content": d["content"]},
            headers=h,
        )
        assert r.status_code == 200, r.text
    return cid


def published(api, tenant, name) -> str:
    cid = create(api, tenant, name)
    assert (
        api.client.post(f"{URL}/{cid}/publish", json={}, headers=api.as_user(tenant)).status_code
        == 200
    )
    return cid


def bulk(api, tenant, action, ids, headers=None, **extra):
    return api.client.post(
        f"{URL}/bulk",
        json={"action": action, "ids": ids, **extra},
        headers=headers or api.as_user(tenant),
    )


def results(r) -> dict[str, str | None]:
    assert r.status_code == 200, r.text
    return {x["id"]: (None if x["ok"] else x["code"]) for x in r.json()["results"]}


# Bulk (FR-003-04)


def test_bulk_publish_reports_each_failure(api, tenant):
    good = create(api, tenant, "Good")
    empty = create(api, tenant, "Empty", question=False)
    unknown = hexid()
    out = results(bulk(api, tenant, "publish", [good, empty, unknown]))
    assert out == {good: None, empty: "invalid_content", unknown: "not_found"}
    status = api.client.get(f"{URL}/{good}", headers=api.as_user(tenant)).json()["status"]
    assert status == "published"


def test_bulk_archive_and_unpublish(api, tenant):
    a, b = published(api, tenant, "A"), published(api, tenant, "B")
    assert results(bulk(api, tenant, "unpublish", [a, b])) == {a: None, b: None}
    assert results(bulk(api, tenant, "unpublish", [a])) == {a: "not_published"}
    assert results(bulk(api, tenant, "archive", [a, b])) == {a: None, b: None}
    assert results(bulk(api, tenant, "archive", [a])) == {a: "already_archived"}


def test_bulk_assign_department(api, tenant):
    a, b = create(api, tenant, "A"), create(api, tenant, "B")
    assert results(bulk(api, tenant, "assign_department", [a, b], departmentId=DEPT)) == {
        a: None,
        b: None,
    }
    again = results(bulk(api, tenant, "assign_department", [a], departmentId=DEPT))
    assert again == {a: None}
    got = api.client.get(f"{URL}/{a}", headers=api.as_user(tenant)).json()["departmentIds"]
    assert got == [DEPT]


def test_bulk_validates_the_request(api, tenant):
    a = create(api, tenant, "A")
    assert bulk(api, tenant, "assign_department", [a]).status_code == 422
    assert bulk(api, tenant, "delete", [a]).status_code == 422
    assert bulk(api, tenant, "archive", []).status_code == 422
    assert bulk(api, tenant, "archive", [hexid() for _ in range(101)]).status_code == 422


def test_bulk_needs_the_action_and_respects_scope(api, tenant):
    a, b = create(api, tenant, "A"), create(api, tenant, "B")
    editor = api.as_user(tenant, actions=[VIEW, CREATE, EDIT])
    assert bulk(api, tenant, "archive", [a], headers=editor).status_code == 403
    scoped = api.as_user(tenant, scope=[a], user_id="2" * 32)
    assert results(bulk(api, tenant, "archive", [a, b], headers=scoped)) == {
        a: None,
        b: "out_of_scope",
    }


def test_bulk_failures_do_not_undo_the_successes(api, tenant, migrated_db):
    a = create(api, tenant, "A")
    bulk(api, tenant, "archive", [a, hexid()])
    with migrated_db.admin() as conn:
        status = conn.execute("SELECT status FROM forms.checklists WHERE id = %s", (a,)).fetchone()
    assert status[0] == 2


# Field types (FR-003-12, 15)


def test_field_types_presets_and_defaults(api, tenant):
    r = api.client.get(f"{API_PREFIX}/field-types", headers=api.as_user(tenant))
    assert r.status_code == 200
    body = r.json()
    assert [t["code"] for t in body["types"]] == [
        "datetime",
        "dropdown",
        "email",
        "multiple-choice",
        "number",
        "phone",
        "rating",
        "slider",
        "text",
        "single-choice",
    ]
    assert [p["name"] for p in body["presets"]] == [
        "Yes / No / N/A",
        "Acceptable / Unacceptable / N/A",
        "Compliant / Low / Medium / High",
        "1 to 5",
    ]
    assert "green" in body["colours"]
    single = next(t for t in body["types"] if t["code"] == "single-choice")
    assert single["defaults"]["type"] == "single-choice"
    assert "id" not in single["defaults"]


def test_field_types_need_view(api, tenant):
    r = api.client.get(f"{API_PREFIX}/field-types", headers=api.as_user(tenant, actions=[CREATE]))
    assert r.status_code == 403


# Favourites (FR-003-20, AC-003-09)


def save_fav(api, tenant, name="Site safety", headers=None, **settings):
    q = yes_no("Is the site safe?")
    q.pop("id")
    return api.client.post(
        FAV,
        json={"name": name, "fieldType": "single-choice", "settings": {**q, **settings}},
        headers=headers or api.as_user(tenant),
    )


def test_a_favourite_keeps_type_settings_and_options(api, tenant, migrated_db):
    r = save_fav(api, tenant)
    assert r.status_code == 201, r.text
    fav = r.json()
    listed = api.client.get(FAV, headers=api.as_user(tenant)).json()
    assert [f["name"] for f in listed] == ["Site safety"]
    assert listed[0]["fieldType"] == "single-choice"
    assert [o["label"] for o in listed[0]["settings"]["options"]] == ["Yes", "No"]
    assert listed[0]["settings"]["text"] == "Is the site safe?"
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT action FROM forms.activity_log WHERE entity_id = %s", (fav["id"],)
        ).fetchall()
    assert [r[0] for r in rows] == ["create"]


def test_favourites_refuse_bad_settings(api, tenant):
    assert save_fav(api, tenant, type="number").status_code == 422  # type mismatch
    assert save_fav(api, tenant, options="x").status_code == 422
    r = save_fav(api, tenant, condition={"questionId": hexid(), "anyOf": [hexid()]})
    assert r.status_code == 201
    assert (
        "condition" not in (r.json()["settings"] or {}) or r.json()["settings"]["condition"] is None
    )


def test_favourites_are_per_user(api, tenant):
    fav = save_fav(api, tenant).json()
    other = api.as_user(tenant, user_id="2" * 32)
    assert api.client.get(FAV, headers=other).json() == []
    r = api.client.put(f"{FAV}/{fav['id']}", json={"name": "Mine"}, headers=other)
    assert r.status_code == 404
    assert api.client.post(f"{FAV}/{fav['id']}/archive", headers=other).status_code == 404


def test_rename_and_remove_a_favourite(api, tenant):
    fav = save_fav(api, tenant).json()
    r = api.client.put(
        f"{FAV}/{fav['id']}", json={"name": "Site checks"}, headers=api.as_user(tenant)
    )
    assert r.status_code == 200
    assert r.json()["name"] == "Site checks"
    r = api.client.post(f"{FAV}/{fav['id']}/archive", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert api.client.get(FAV, headers=api.as_user(tenant)).json() == []


def test_favourites_need_create_or_edit(api, tenant):
    viewer = api.as_user(tenant, actions=[VIEW])
    assert save_fav(api, tenant, headers=viewer).status_code == 403
    editor = api.as_user(tenant, actions=[VIEW, EDIT])
    assert save_fav(api, tenant, headers=editor).status_code == 201


# Reads for other modules (FR-003-35, AC-003-11)


def test_published_lists_checklists_in_use_only(api, tenant):
    live = published(api, tenant, "Live")
    paused = published(api, tenant, "Paused")
    create(api, tenant, "Draft only")
    api.client.post(f"{URL}/{paused}/unpublish", headers=api.as_user(tenant))
    r = api.client.get(f"{API_PREFIX}/published", headers=api.as_user(tenant))
    assert r.status_code == 200
    items = r.json()["items"]
    assert [(i["checklistId"], i["number"], i["questionCount"]) for i in items] == [(live, 1, 1)]


def test_archived_checklists_leave_the_published_list_until_restored(api, tenant):
    """AC-003-11."""
    cid = published(api, tenant, "Live")
    api.client.post(f"{URL}/{cid}/archive", headers=api.as_user(tenant))
    listed = api.client.get(f"{API_PREFIX}/published", headers=api.as_user(tenant)).json()
    assert listed["total"] == 0
    api.client.post(f"{URL}/{cid}/restore", headers=api.as_user(tenant))
    listed = api.client.get(f"{API_PREFIX}/published", headers=api.as_user(tenant)).json()
    assert [i["checklistId"] for i in listed["items"]] == [cid]


def test_published_search_and_scope(api, tenant):
    a = published(api, tenant, "Kitchen")
    published(api, tenant, "Pool")
    r = api.client.get(
        f"{API_PREFIX}/published", params={"search": "kit"}, headers=api.as_user(tenant)
    )
    assert [i["checklistId"] for i in r.json()["items"]] == [a]
    scoped = api.as_user(tenant, scope=[a], user_id="2" * 32)
    r = api.client.get(f"{API_PREFIX}/published", headers=scoped)
    assert [i["name"] for i in r.json()["items"]] == ["Kitchen"]


def test_a_version_is_readable_by_id_within_scope(api, tenant, migrated_db):
    cid = published(api, tenant, "Live")
    vid = api.client.get(f"{API_PREFIX}/published", headers=api.as_user(tenant)).json()["items"][0][
        "versionId"
    ]
    r = api.client.get(f"{API_PREFIX}/versions/{vid}", headers=api.as_user(tenant))
    assert r.status_code == 200
    body = r.json()
    assert (body["checklistId"], body["number"], body["name"]) == (cid, 1, "Live")
    assert body["content"]["pages"][0]["sections"][0]["questions"][0]["type"] == "single-choice"
    scoped = api.as_user(tenant, scope=[hexid()], user_id="2" * 32)
    r = api.client.get(f"{API_PREFIX}/versions/{vid}", headers=scoped)
    assert r.json()["error"]["code"] == "out_of_scope"
    other = api.as_user(uuid.uuid4().hex)
    assert api.client.get(f"{API_PREFIX}/versions/{vid}", headers=other).status_code == 404


def test_draft_versions_are_not_readable_by_id(api, tenant, migrated_db):
    cid = create(api, tenant, "Draft")
    with migrated_db.admin() as conn:
        vid = conn.execute(
            "SELECT draft_version_id FROM forms.checklists WHERE id = %s", (cid,)
        ).fetchone()[0]
    assert (
        api.client.get(f"{API_PREFIX}/versions/{vid}", headers=api.as_user(tenant)).status_code
        == 404
    )


def test_module_reads_need_view(api, tenant):
    h = api.as_user(tenant, actions=[ARCHIVE])
    assert api.client.get(f"{API_PREFIX}/published", headers=h).status_code == 403
