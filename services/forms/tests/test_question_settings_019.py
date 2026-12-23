"""Disabled questions at publish (019 T1; FR-019-01, 02; AC-019-01, 02, 08)."""

from .test_drafts_api import URL, create, draft, publish, save, with_questions, yes_no


def questions(content: dict) -> list[dict]:
    return content["pages"][0]["sections"][0]["questions"]


def test_published_version_has_no_disabled_question_and_the_draft_keeps_it(api, tenant):
    """AC-019-01 and FR-019-01: left out of the version, still in the draft."""
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    on, off = yes_no(text="Is the floor clean?"), yes_no(text="Is the bin empty?", enabled=False)
    assert save(api, tenant, cid, d["revision"], with_questions(d["content"], on, off)).is_success

    r = publish(api, tenant, cid)
    assert r.status_code == 200, r.text
    assert r.json()["publishedVersion"] == 1

    version = api.client.get(f"{URL}/{cid}/versions/1", headers=api.as_user(tenant)).json()
    assert [q["id"] for q in questions(version["content"])] == [on["id"]]
    assert version["questionCount"] == 1

    kept = draft(api, tenant, cid)
    assert [(q["id"], q["enabled"]) for q in questions(kept["content"])] == [
        (on["id"], True),
        (off["id"], False),
    ]


def test_without_disabled_questions_publish_leaves_no_draft(api, tenant):
    """AC-019-08: content as before 019 publishes as before."""
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    assert save(api, tenant, cid, d["revision"], with_questions(d["content"], yes_no())).is_success
    out = publish(api, tenant, cid).json()
    assert (out["status"], out["publishedVersion"]) == ("published", 1)
    q = questions(draft(api, tenant, cid)["content"])[0]
    assert (q["enabled"], q["picture"], q["tagIds"], q["actionRequired"]) == (True, None, [], False)
    assert q["notifyOnFail"] == {"userIds": [], "roleIds": []}


def test_condition_on_a_disabled_question_refuses_publish(api, tenant):
    """AC-019-02: refused, naming both questions."""
    cid = create(api, tenant)["id"]
    d = draft(api, tenant, cid)
    first = yes_no(text="Is the floor clean?", enabled=False)
    failed = first["options"][1]["id"]
    second = yes_no(text="Was it mopped?", condition={"questionId": first["id"], "anyOf": [failed]})
    body = with_questions(d["content"], first, second)
    assert save(api, tenant, cid, d["revision"], body).is_success

    r = publish(api, tenant, cid)
    assert r.status_code == 422
    problems = r.json()["error"]["details"]["problems"]
    hit = [p for p in problems if p["code"] == "condition_on_disabled"]
    assert len(hit) == 1 and hit[0]["questionId"] == second["id"]
    assert "Was it mopped?" in hit[0]["message"] and "Is the floor clean?" in hit[0]["message"]
