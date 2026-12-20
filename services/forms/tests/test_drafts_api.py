"""Draft, publish and version API (003 T8; FR-003-22, 30 to 34; AC-003-02 to 06, 13)."""

import uuid

from getaudits_forms.access import ARCHIVE, CREATE, EDIT, VIEW
from getaudits_forms.app import API_PREFIX

URL = f"{API_PREFIX}/checklists"


def hexid() -> str:
    return uuid.uuid4().hex


def create(api, tenant, name="Kitchen hygiene") -> dict:
    r = api.client.post(URL, json={"name": name}, headers=api.as_user(tenant))
    assert r.status_code == 201, r.text
    return r.json()


def draft(api, tenant, cid, headers=None) -> dict:
    r = api.client.get(f"{URL}/{cid}/draft", headers=headers or api.as_user(tenant))
    assert r.status_code == 200, r.text
    return r.json()


def yes_no(qid: str | None = None, text="Is the floor clean?", **extra) -> dict:
    return {
        "id": qid or hexid(),
        "type": "single-choice",
        "text": text,
        "options": [
            {"id": hexid(), "label": "Yes", "colour": "green", "score": 1},
            {"id": hexid(), "label": "No", "colour": "red", "score": 0, "failed": True},
            {"id": hexid(), "label": "N/A", "na": True},
        ],
        **extra,
    }


def with_questions(content: dict, *questions: dict) -> dict:
    content["pages"][0]["sections"][0]["questions"] = list(questions)
    return content


def save(api, tenant, cid, revision, content, headers=None):
    return api.client.put(
        f"{URL}/{cid}/draft",
        json={"revision": revision, "content": content},
        headers=headers or api.as_user(tenant),
    )


def ready(api, tenant, name="Kitchen hygiene") -> tuple[str, dict]:
    """A checklist whose draft holds one Yes / No / N/A question (AC-003-02)."""
    cid = create(api, tenant, name)["id"]
    d = draft(api, tenant, cid)
    r = save(api, tenant, cid, d["revision"], with_questions(d["content"], yes_no()))
    assert r.status_code == 200, r.text
    return cid, r.json()


def publish(api, tenant, cid, headers=None):
    return api.client.post(f"{URL}/{cid}/publish", json={}, headers=headers or api.as_user(tenant))


def details(api, tenant, cid) -> dict:
    return api.client.get(f"{URL}/{cid}", headers=api.as_user(tenant)).json()


def actions(db, tenant, cid) -> list[str]:
    with db.admin() as conn:
        rows = conn.execute(
            "SELECT action FROM forms.activity_log WHERE tenant_id = %s AND entity_id = %s"
            " ORDER BY at, id",
            (tenant, cid),
        ).fetchall()
    return [r[0] for r in rows]


# Draft read and save (FR-003-22, AC-003-06)


def test_new_checklist_draft_is_revision_one(api, tenant):
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    assert d["revision"] == 1
    assert d["hasDraft"] is True
    assert len(d["content"]["pages"]) == 1


def test_save_bumps_the_revision_and_updates_counts(api, tenant):
    cid, saved = ready(api, tenant)
    assert saved["revision"] == 2
    out = details(api, tenant, cid)
    assert (out["questionCount"], out["sectionCount"], out["maxScore"]) == (1, 1, 1)
    assert draft(api, tenant, cid)["content"]["pages"][0]["sections"][0]["questions"][0]["text"]


def test_an_out_of_date_save_is_refused_and_the_first_change_stays(api, tenant):
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    first = with_questions(d["content"], yes_no(text="First"))
    assert save(api, tenant, cid, 1, first).status_code == 200
    second = with_questions(draft(api, tenant, cid)["content"], yes_no(text="Second"))
    r = save(api, tenant, cid, 1, second)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "stale_draft"
    questions = draft(api, tenant, cid)["content"]["pages"][0]["sections"][0]["questions"]
    assert [q["text"] for q in questions] == ["First"]


def test_save_refuses_invalid_content(api, tenant):
    cid = create(api, tenant)["id"]
    bad = {"pages": [{"id": "not-an-id"}]}
    r = save(api, tenant, cid, 1, bad)
    assert r.status_code == 422


def test_save_refuses_a_move_that_breaks_a_condition(api, tenant):
    """AC-003-05: B shows when A is No; moving A after B is refused, naming B."""
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    a = yes_no(text="A")
    no = a["options"][1]["id"]
    b = yes_no(text="B", condition={"questionId": a["id"], "anyOf": [no]})
    assert save(api, tenant, cid, 1, with_questions(d["content"], a, b)).status_code == 200
    moved = with_questions(draft(api, tenant, cid)["content"], b, a)
    r = save(api, tenant, cid, 2, moved)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "condition_order"
    assert [p["questionId"] for p in err["details"]["problems"]] == [b["id"]]


def test_save_refuses_content_over_two_megabytes(api, tenant):
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    big = [yes_no(text="x" * 2000, help="y" * 1000) for _ in range(700)]
    r = save(api, tenant, cid, 1, with_questions(d["content"], *big))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "too_large"


def test_saving_needs_the_edit_action(api, tenant):
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    viewer = api.as_user(tenant, actions=[VIEW])
    assert draft(api, tenant, cid, headers=viewer)["revision"] == 1
    assert save(api, tenant, cid, 1, d["content"], headers=viewer).status_code == 403


def test_another_tenant_cannot_read_or_save_the_draft(api, tenant):
    cid = create(api, tenant)["id"]
    other = api.as_user(uuid.uuid4().hex)
    assert api.client.get(f"{URL}/{cid}/draft", headers=other).status_code == 404
    content = draft(api, tenant, cid)["content"]
    assert save(api, tenant, cid, 1, content, headers=other).status_code == 404


def test_archived_drafts_cannot_be_saved(api, tenant):
    cid = create(api, tenant)["id"]
    content = draft(api, tenant, cid)["content"]
    api.client.post(f"{URL}/{cid}/archive", headers=api.as_user(tenant))
    r = save(api, tenant, cid, 1, content)
    assert r.json()["error"]["code"] == "archived"


# Publish (FR-003-30, AC-003-02, AC-003-04)


def test_publish_makes_version_one(api, tenant, migrated_db):
    cid, _ = ready(api, tenant)
    r = publish(api, tenant, cid)
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["status"], out["publishedVersion"], out["inUse"]) == ("published", 1, True)
    assert (out["questionCount"], out["sectionCount"], out["maxScore"]) == (1, 1, 1)
    assert actions(migrated_db, tenant, cid) == ["create", "update_draft", "publish"]


def test_publish_refuses_problems_and_publishes_nothing(api, tenant):
    """AC-003-04: a choice question with one option is named; nothing is published."""
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    q = yes_no()
    q["options"] = q["options"][:1]
    save(api, tenant, cid, 1, with_questions(d["content"], q))
    r = publish(api, tenant, cid)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "invalid_content"
    assert q["id"] in {p["questionId"] for p in err["details"]["problems"]}
    assert details(api, tenant, cid)["publishedVersion"] is None


def test_validate_lists_problems_without_publishing(api, tenant):
    cid = create(api, tenant)["id"]
    r = api.client.post(f"{URL}/{cid}/draft/validate", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert [p["code"] for p in r.json()["problems"]] == ["no_questions"]


def test_publish_with_an_older_revision_is_refused(api, tenant):
    cid, saved = ready(api, tenant)
    r = api.client.post(
        f"{URL}/{cid}/publish",
        json={"revision": saved["revision"] - 1},
        headers=api.as_user(tenant),
    )
    assert r.json()["error"]["code"] == "stale_draft"


def test_publish_needs_the_edit_action(api, tenant):
    cid, _ = ready(api, tenant)
    assert publish(api, tenant, cid, api.as_user(tenant, actions=[VIEW, CREATE])).status_code == 403


# Editing a published checklist (FR-003-31, AC-003-03)


def test_editing_a_published_checklist_starts_a_draft_and_keeps_version_one(api, tenant):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    d = draft(api, tenant, cid)
    assert (d["hasDraft"], d["revision"]) == (False, 0)
    question = d["content"]["pages"][0]["sections"][0]["questions"][0]
    original = question["text"]
    question["text"] = "Is the floor dry?"
    r = save(api, tenant, cid, 0, d["content"])
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    assert details(api, tenant, cid)["status"] == "changes"
    v1 = api.client.get(f"{URL}/{cid}/versions/1", headers=api.as_user(tenant)).json()
    assert v1["content"]["pages"][0]["sections"][0]["questions"][0]["text"] == original
    assert save(api, tenant, cid, 0, d["content"]).json()["error"]["code"] == "stale_draft"


def test_republish_makes_version_two_with_the_same_ids(api, tenant):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    d = draft(api, tenant, cid)
    save(api, tenant, cid, 0, d["content"])
    out = publish(api, tenant, cid).json()
    assert (out["status"], out["publishedVersion"]) == ("published", 2)
    history = api.client.get(f"{URL}/{cid}/versions", headers=api.as_user(tenant)).json()
    assert [v["number"] for v in history] == [2, 1]
    assert history[0]["publishedByName"] == "Ada Lovelace"
    v1 = api.client.get(f"{URL}/{cid}/versions/1", headers=api.as_user(tenant)).json()
    v2 = api.client.get(f"{URL}/{cid}/versions/2", headers=api.as_user(tenant)).json()
    assert v1["content"] == v2["content"]  # BR-003-06: ids kept across versions


def test_publish_without_a_draft_is_refused_while_in_use(api, tenant):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    assert publish(api, tenant, cid).json()["error"]["code"] == "no_draft"


# Discard (FR-003-32)


def test_discard_returns_to_the_published_version(api, tenant, migrated_db):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    save(api, tenant, cid, 0, draft(api, tenant, cid)["content"])
    r = api.client.post(f"{URL}/{cid}/discard-draft", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert r.json()["status"] == "published"
    assert draft(api, tenant, cid)["hasDraft"] is False
    assert actions(migrated_db, tenant, cid)[-1] == "discard_draft"


def test_a_never_published_checklist_cannot_discard_its_draft(api, tenant):
    cid = create(api, tenant)["id"]
    r = api.client.post(f"{URL}/{cid}/discard-draft", headers=api.as_user(tenant))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "never_published"


def test_discard_without_a_draft_is_refused(api, tenant):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    r = api.client.post(f"{URL}/{cid}/discard-draft", headers=api.as_user(tenant))
    assert r.json()["error"]["code"] == "no_draft"


# Unpublish (FR-003-33)


def test_unpublish_then_publish_again_uses_the_same_version(api, tenant, migrated_db):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    r = api.client.post(f"{URL}/{cid}/unpublish", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert (r.json()["inUse"], r.json()["publishedVersion"]) == (False, 1)
    again = api.client.post(f"{URL}/{cid}/unpublish", headers=api.as_user(tenant))
    assert again.json()["error"]["code"] == "not_published"
    out = publish(api, tenant, cid).json()
    assert (out["inUse"], out["publishedVersion"]) == (True, 1)
    assert actions(migrated_db, tenant, cid)[-2:] == ["unpublish", "publish"]


def test_unpublish_needs_the_archive_action(api, tenant):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    editor = api.as_user(tenant, actions=[VIEW, CREATE, EDIT])
    assert api.client.post(f"{URL}/{cid}/unpublish", headers=editor).status_code == 403
    allowed = api.as_user(tenant, actions=[ARCHIVE])
    assert api.client.post(f"{URL}/{cid}/unpublish", headers=allowed).status_code == 200


def test_a_never_published_checklist_cannot_be_unpublished(api, tenant):
    cid = create(api, tenant)["id"]
    r = api.client.post(f"{URL}/{cid}/unpublish", headers=api.as_user(tenant))
    assert r.json()["error"]["code"] == "not_published"


# Versions (FR-003-34)


def test_unknown_version_is_404(api, tenant):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    for n in ("2", "0", "x"):
        r = api.client.get(f"{URL}/{cid}/versions/{n}", headers=api.as_user(tenant))
        assert r.status_code in (404, 422), n
    assert api.client.get(f"{URL}/{cid}/versions/2", headers=api.as_user(tenant)).status_code == 404


def test_a_draft_can_start_from_an_older_version(api, tenant, migrated_db):
    cid, _ = ready(api, tenant)
    publish(api, tenant, cid)
    d = draft(api, tenant, cid)
    d["content"]["pages"][0]["sections"][0]["questions"][0]["text"] = "Changed"
    save(api, tenant, cid, 0, d["content"])
    publish(api, tenant, cid)
    r = api.client.post(
        f"{URL}/{cid}/versions/1/to-draft", json={"revision": 0}, headers=api.as_user(tenant)
    )
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    text = draft(api, tenant, cid)["content"]["pages"][0]["sections"][0]["questions"][0]["text"]
    assert text == "Is the floor clean?"
    assert details(api, tenant, cid)["status"] == "changes"
    assert actions(migrated_db, tenant, cid)[-1] == "to_draft"
    stale = api.client.post(
        f"{URL}/{cid}/versions/1/to-draft", json={"revision": 0}, headers=api.as_user(tenant)
    )
    assert stale.json()["error"]["code"] == "stale_draft"


def test_a_scoped_user_cannot_reach_other_drafts(api, tenant):
    cid = create(api, tenant)["id"]
    scoped = api.as_user(tenant, scope=[hexid()], user_id="2" * 32)
    for method, path in (
        ("get", "draft"),
        ("post", "publish"),
        ("get", "versions"),
        ("post", "discard-draft"),
    ):
        kwargs = {"json": {}} if path == "publish" else {}
        r = getattr(api.client, method)(f"{URL}/{cid}/{path}", headers=scoped, **kwargs)
        assert r.json()["error"]["code"] == "out_of_scope", path


def test_an_incident_form_needs_a_category_question_to_publish(api, tenant):
    """007 FR-007-34: the problem is named and nothing is published."""
    cid = create(api, tenant, "Incident report")["id"]
    d = draft(api, tenant, cid)
    content = {**with_questions(d["content"], yes_no(incidentRole="severity")), "kind": "incident"}
    r = save(api, tenant, cid, d["revision"], content)
    assert r.status_code == 200, r.text
    r = publish(api, tenant, cid)
    assert r.status_code == 422
    problems = r.json()["error"]["details"]["problems"]
    assert "incident_category_missing" in {p["code"] for p in problems}
    assert details(api, tenant, cid)["publishedVersion"] is None


def test_an_incident_form_with_a_category_publishes_and_keeps_its_roles(api, tenant):
    cid = create(api, tenant, "Incident report")["id"]
    d = draft(api, tenant, cid)
    questions = (yes_no(incidentRole="category"), yes_no(text="How bad?", incidentRole="severity"))
    content = {**with_questions(d["content"], *questions), "kind": "incident"}
    assert save(api, tenant, cid, d["revision"], content).status_code == 200
    assert publish(api, tenant, cid).status_code == 200
    saved = draft(api, tenant, cid)["content"]
    assert saved["kind"] == "incident"
    roles = [q["incidentRole"] for q in saved["pages"][0]["sections"][0]["questions"]]
    assert roles == ["category", "severity"]


def test_a_role_on_an_audit_checklist_is_refused_on_save(api, tenant):
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    r = save(
        api,
        tenant,
        cid,
        d["revision"],
        with_questions(d["content"], yes_no(incidentRole="category")),
    )
    assert r.status_code == 422
