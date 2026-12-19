"""Checklist API (003 T7; FR-003-01 to 07, 41, 43; AC-003-01, 07, 13; BR-003-01)."""

import uuid

import pytest
from getaudits_forms.access import ARCHIVE, CREATE, EDIT, VIEW
from getaudits_forms.app import API_PREFIX

URL = f"{API_PREFIX}/checklists"
DEPT_A, DEPT_B = "d" * 32, "e" * 32
TAG = "f" * 32
OTHER_USER = "2" * 32


def create(api, tenant, name="Kitchen hygiene", headers=None, **body):
    r = api.client.post(URL, json={"name": name, **body}, headers=headers or api.as_user(tenant))
    assert r.status_code == 201, r.text
    return r.json()


def listing(api, tenant, headers=None, **params):
    r = api.client.get(URL, params=params, headers=headers or api.as_user(tenant))
    assert r.status_code == 200, r.text
    return r.json()


def names(page) -> list[str]:
    return [c["name"] for c in page["items"]]


def publish_by_sql(db, tenant: str, checklist_id: str, keep_draft: bool = False) -> None:
    """Make a checklist published (T8 owns the real publish; T7 only reads the states)."""
    with db.admin() as conn:
        draft = conn.execute(
            "SELECT draft_version_id FROM forms.checklists WHERE tenant_id = %s AND id = %s",
            (tenant, checklist_id),
        ).fetchone()[0]
        conn.execute(
            "UPDATE forms.checklist_versions SET state = 2, number = 1, published_at = now()"
            " WHERE id = %s",
            (draft,),
        )
        new_draft = None
        if keep_draft:
            new_draft = uuid.uuid4().hex
            conn.execute(
                "INSERT INTO forms.checklist_versions (id, tenant_id, checklist_id, content)"
                " SELECT %s, tenant_id, checklist_id, content FROM forms.checklist_versions"
                " WHERE id = %s",
                (new_draft, draft),
            )
        conn.execute(
            "UPDATE forms.checklists SET published_version_id = %s, draft_version_id = %s,"
            " in_use = true WHERE id = %s",
            (draft, new_draft, checklist_id),
        )


def activity(db, tenant: str, entity_id: str) -> list[tuple[str, str]]:
    with db.admin() as conn:
        rows = conn.execute(
            "SELECT action, user_id FROM forms.activity_log"
            " WHERE tenant_id = %s AND entity_id = %s ORDER BY at, id",
            (tenant, entity_id),
        ).fetchall()
    return [(a, u) for a, u in rows]


# Create (FR-003-03, AC-003-01)


def test_create_makes_a_draft_with_one_page_and_one_section(api, tenant, migrated_db):
    out = create(api, tenant, description="Daily", tagIds=[TAG], departmentIds=[DEPT_A])
    assert out["status"] == "draft"
    assert out["publishedVersion"] is None
    assert out["ownerName"] == "Ada Lovelace"
    assert out["ownerUserId"] == "1" * 32
    assert out["tagIds"] == [TAG]
    assert out["departmentIds"] == [DEPT_A]
    assert out["archived"] is False
    assert (out["questionCount"], out["sectionCount"]) == (0, 1)
    assert names(listing(api, tenant)) == ["Kitchen hygiene"]
    with migrated_db.admin() as conn:
        content = conn.execute(
            "SELECT v.content FROM forms.checklist_versions v JOIN forms.checklists c"
            " ON c.draft_version_id = v.id WHERE c.id = %s",
            (out["id"],),
        ).fetchone()[0]
    assert len(content["pages"]) == 1
    assert len(content["pages"][0]["sections"]) == 1
    assert activity(migrated_db, tenant, out["id"]) == [("create", "1" * 32)]


def test_create_trims_the_name(api, tenant):
    assert create(api, tenant, name="  Fire safety  ")["name"] == "Fire safety"


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 201},
        {"name": "ok", "description": "x" * 2001},
        {"name": "ok", "tagIds": ["not-an-id"]},
        {"name": "ok", "departmentIds": ["D" * 32]},
    ],
)
def test_create_validates_fields(api, tenant, body):
    r = api.client.post(URL, json=body, headers=api.as_user(tenant))
    assert r.status_code == 422


def test_active_names_are_unique_ignoring_case(api, tenant):
    create(api, tenant, name="Kitchen hygiene")
    r = api.client.post(URL, json={"name": "KITCHEN hygiene"}, headers=api.as_user(tenant))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_name"


def test_create_needs_the_create_action(api, tenant):
    r = api.client.post(URL, json={"name": "x"}, headers=api.as_user(tenant, actions=[VIEW]))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_a_user_limited_to_some_checklists_cannot_create(api, tenant):
    headers = api.as_user(tenant, scope=["c" * 32])
    r = api.client.post(URL, json={"name": "x"}, headers=headers)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"


# List (FR-003-01, 02)


def test_list_needs_the_view_action(api, tenant):
    r = api.client.get(URL, headers=api.as_user(tenant, actions=[CREATE]))
    assert r.status_code == 403


def test_list_statuses_and_status_filter(api, tenant, migrated_db):
    draft = create(api, tenant, name="Draft one")
    published = create(api, tenant, name="Published one")
    changed = create(api, tenant, name="Changed one")
    publish_by_sql(migrated_db, tenant, published["id"])
    publish_by_sql(migrated_db, tenant, changed["id"], keep_draft=True)
    by_name = {c["name"]: c for c in listing(api, tenant)["items"]}
    assert by_name["Draft one"]["status"] == "draft"
    assert by_name["Published one"]["status"] == "published"
    assert by_name["Published one"]["publishedVersion"] == 1
    assert by_name["Changed one"]["status"] == "changes"
    assert names(listing(api, tenant, status="draft")) == ["Draft one"]
    assert names(listing(api, tenant, status="published", sort="name")) == [
        "Changed one",
        "Published one",
    ]
    assert names(listing(api, tenant, status="changes")) == ["Changed one"]
    assert draft["id"] not in {c["id"] for c in listing(api, tenant, status="published")["items"]}


def test_list_search_department_owner_and_tag_filters(api, tenant):
    create(api, tenant, name="Kitchen hygiene", description="daily", departmentIds=[DEPT_A])
    create(api, tenant, name="Fire safety", description="Kitchen fire doors", tagIds=[TAG])
    other = api.as_user(tenant, user_id=OTHER_USER, name="Grace Hopper")
    create(api, tenant, name="Pool checks", headers=other, departmentIds=[DEPT_B])
    assert names(listing(api, tenant, search="kitchen", sort="name")) == [
        "Fire safety",
        "Kitchen hygiene",
    ]
    assert names(listing(api, tenant, department=DEPT_A)) == ["Kitchen hygiene"]
    assert names(listing(api, tenant, owner=OTHER_USER)) == ["Pool checks"]
    assert names(listing(api, tenant, tag=TAG)) == ["Fire safety"]


def test_search_treats_wildcards_as_text(api, tenant):
    create(api, tenant, name="100% check")
    create(api, tenant, name="Other")
    assert names(listing(api, tenant, search="%")) == ["100% check"]


def test_list_sorts_and_pages(api, tenant):
    for n in ("Bravo", "Alpha", "Charlie"):
        create(api, tenant, name=n)
    assert names(listing(api, tenant, sort="name")) == ["Alpha", "Bravo", "Charlie"]
    assert names(listing(api, tenant)) == ["Charlie", "Alpha", "Bravo"]  # updated, newest first
    assert names(listing(api, tenant, sort="used")) == ["Alpha", "Bravo", "Charlie"]
    page = listing(api, tenant, sort="name", page=2, size=2)
    assert names(page) == ["Charlie"]
    assert (page["total"], page["totalPages"], page["page"]) == (3, 2, 2)


def test_unknown_sort_or_status_is_422(api, tenant):
    for params in ({"sort": "nope"}, {"status": "nope"}, {"department": "bad"}):
        r = api.client.get(URL, params=params, headers=api.as_user(tenant))
        assert r.status_code == 422, params


# Scope (FR-003-41, AC-003-07)


def test_a_scoped_user_sees_and_reads_only_their_checklists(api, tenant):
    allowed = create(api, tenant, name="Allowed")
    hidden = create(api, tenant, name="Hidden")
    scoped = api.as_user(tenant, scope=[allowed["id"]], user_id=OTHER_USER)
    assert names(listing(api, tenant, headers=scoped)) == ["Allowed"]
    assert api.client.get(f"{URL}/{allowed['id']}", headers=scoped).status_code == 200
    r = api.client.get(f"{URL}/{hidden['id']}", headers=scoped)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "out_of_scope"
    r = api.client.post(f"{URL}/{hidden['id']}/archive", headers=scoped)
    assert r.json()["error"]["code"] == "out_of_scope"


def test_department_and_tag_scopes_are_dynamic(api, tenant):
    """002 plan A18: a set limited by department or tag reaches checklists added later."""
    in_dept = create(api, tenant, name="Dept", departmentIds=[DEPT_A])
    tagged = create(api, tenant, name="Tagged", tagIds=[TAG])
    other = create(api, tenant, name="Other", departmentIds=[DEPT_B])
    scoped = api.as_user(tenant, departments=[DEPT_A], tags=[TAG], user_id=OTHER_USER)
    assert sorted(names(listing(api, tenant, headers=scoped))) == ["Dept", "Tagged"]
    assert api.client.get(f"{URL}/{in_dept['id']}", headers=scoped).status_code == 200
    assert api.client.get(f"{URL}/{tagged['id']}", headers=scoped).status_code == 200
    r = api.client.get(f"{URL}/{other['id']}", headers=scoped)
    assert r.json()["error"]["code"] == "out_of_scope"
    later = create(api, tenant, name="Later", departmentIds=[DEPT_B, DEPT_A])
    assert sorted(names(listing(api, tenant, headers=scoped))) == ["Dept", "Later", "Tagged"]
    assert api.client.get(f"{URL}/{later['id']}", headers=scoped).status_code == 200
    r = api.client.post(URL, json={"name": "New"}, headers=scoped)
    assert r.json()["error"]["code"] == "out_of_scope"


def test_another_tenant_cannot_see_or_change_a_checklist(api, tenant):
    out = create(api, tenant)
    other_tenant = uuid.uuid4().hex
    assert listing(api, other_tenant)["total"] == 0
    for method, path in (
        ("get", out["id"]),
        ("put", out["id"]),
        ("post", f"{out['id']}/archive"),
        ("post", f"{out['id']}/duplicate"),
    ):
        kwargs = {"json": {"name": "x"}} if method == "put" else {}
        r = getattr(api.client, method)(
            f"{URL}/{path}", headers=api.as_user(other_tenant), **kwargs
        )
        assert r.status_code == 404, (method, path)


def test_bad_id_is_404(api, tenant):
    assert api.client.get(f"{URL}/nope", headers=api.as_user(tenant)).status_code == 404


# Details (FR-003-03)


def test_edit_details(api, tenant, migrated_db):
    out = create(api, tenant)
    r = api.client.put(
        f"{URL}/{out['id']}",
        json={"name": "Kitchen hygiene v2", "description": "New", "departmentIds": [DEPT_B]},
        headers=api.as_user(tenant),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["name"], body["description"], body["departmentIds"]) == (
        "Kitchen hygiene v2",
        "New",
        [DEPT_B],
    )
    assert body["tagIds"] == []
    assert [a for a, _ in activity(migrated_db, tenant, out["id"])] == ["create", "update"]


def test_edit_needs_the_edit_action_and_keeps_names_unique(api, tenant):
    out = create(api, tenant, name="One")
    create(api, tenant, name="Two")
    viewer = api.as_user(tenant, actions=[VIEW])
    assert (
        api.client.put(f"{URL}/{out['id']}", json={"name": "x"}, headers=viewer).status_code == 403
    )
    r = api.client.put(f"{URL}/{out['id']}", json={"name": "two"}, headers=api.as_user(tenant))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_name"
    r = api.client.put(f"{URL}/{out['id']}", json={"name": "ONE"}, headers=api.as_user(tenant))
    assert r.status_code == 200  # renaming to itself in another case is fine


def test_archived_checklist_details_cannot_be_edited(api, tenant):
    out = create(api, tenant)
    api.client.post(f"{URL}/{out['id']}/archive", headers=api.as_user(tenant))
    r = api.client.put(f"{URL}/{out['id']}", json={"name": "x"}, headers=api.as_user(tenant))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "archived"


# Archive and restore (FR-003-07, AC-003-13)


def test_archive_and_restore(api, tenant, migrated_db):
    out = create(api, tenant)
    r = api.client.post(f"{URL}/{out['id']}/archive", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert r.json()["archived"] is True
    assert listing(api, tenant)["total"] == 0
    assert names(listing(api, tenant, archived="true")) == ["Kitchen hygiene"]
    r = api.client.post(f"{URL}/{out['id']}/archive", headers=api.as_user(tenant))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "already_archived"
    r = api.client.post(f"{URL}/{out['id']}/restore", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert r.json()["archived"] is False
    assert names(listing(api, tenant)) == ["Kitchen hygiene"]
    r = api.client.post(f"{URL}/{out['id']}/restore", headers=api.as_user(tenant))
    assert r.json()["error"]["code"] == "not_archived"
    assert [a for a, _ in activity(migrated_db, tenant, out["id"])] == [
        "create",
        "archive",
        "restore",
    ]


def test_archive_keeps_the_published_version(api, tenant, migrated_db):
    out = create(api, tenant)
    publish_by_sql(migrated_db, tenant, out["id"])
    api.client.post(f"{URL}/{out['id']}/archive", headers=api.as_user(tenant))
    restored = api.client.post(f"{URL}/{out['id']}/restore", headers=api.as_user(tenant)).json()
    assert (restored["status"], restored["publishedVersion"]) == ("published", 1)


def test_archived_names_can_be_reused_but_restore_then_conflicts(api, tenant):
    old = create(api, tenant)
    api.client.post(f"{URL}/{old['id']}/archive", headers=api.as_user(tenant))
    create(api, tenant)  # same name, allowed now
    r = api.client.post(f"{URL}/{old['id']}/restore", headers=api.as_user(tenant))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_name"


def test_archive_and_restore_need_the_archive_action(api, tenant):
    out = create(api, tenant)
    editor = api.as_user(tenant, actions=[VIEW, CREATE, EDIT])
    assert api.client.post(f"{URL}/{out['id']}/archive", headers=editor).status_code == 403
    api.client.post(f"{URL}/{out['id']}/archive", headers=api.as_user(tenant, actions=[ARCHIVE]))
    assert api.client.post(f"{URL}/{out['id']}/restore", headers=editor).status_code == 403


# Duplicate (FR-003-05)


def test_duplicate_names_copies_and_numbers_them(api, tenant, migrated_db):
    out = create(api, tenant, departmentIds=[DEPT_A])
    first = api.client.post(f"{URL}/{out['id']}/duplicate", headers=api.as_user(tenant))
    assert first.status_code == 201, first.text
    assert first.json()["name"] == "Copy of Kitchen hygiene"
    assert first.json()["status"] == "draft"
    assert first.json()["departmentIds"] == [DEPT_A]
    second = api.client.post(f"{URL}/{out['id']}/duplicate", headers=api.as_user(tenant))
    assert second.json()["name"] == "Copy of Kitchen hygiene (2)"
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT v.content FROM forms.checklist_versions v JOIN forms.checklists c"
            " ON c.draft_version_id = v.id WHERE c.id IN (%s, %s)",
            (out["id"], first.json()["id"]),
        ).fetchall()
    assert rows[0][0] == rows[1][0]
    assert activity(migrated_db, tenant, first.json()["id"]) == [("duplicate", "1" * 32)]


def test_duplicate_of_a_published_checklist_copies_its_published_content(api, tenant, migrated_db):
    out = create(api, tenant)
    publish_by_sql(migrated_db, tenant, out["id"])
    copy = api.client.post(f"{URL}/{out['id']}/duplicate", headers=api.as_user(tenant)).json()
    assert (copy["status"], copy["publishedVersion"]) == ("draft", None)
    assert copy["sectionCount"] == 1


def test_duplicate_needs_the_create_action(api, tenant):
    out = create(api, tenant)
    viewer = api.as_user(tenant, actions=[VIEW])
    assert api.client.post(f"{URL}/{out['id']}/duplicate", headers=viewer).status_code == 403
