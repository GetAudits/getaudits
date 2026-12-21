"""A checklist made from an AI draft carries the AI draft flag (010 T5; FR-010-07; AC-010-02;
plan A11).

The create route takes `origin: "ai"` with the draft's content; the flag stays until a person
saves an edit to the content or publishes it, and the activity log records "Created from an AI
draft" (action `create_from_ai_draft`).
"""

from getaudits_forms.access import VIEW
from getaudits_shared.checklist import starter

from .test_drafts_api import (
    URL,
    actions,
    create,
    details,
    draft,
    publish,
    save,
    with_questions,
    yes_no,
)


def ai_content() -> dict:
    """The shape a Copilot draft takes (`getaudits_copilot.drafts.to_content`)."""
    content = starter().model_dump(by_alias=True, exclude_none=True)
    content["pages"][0]["sections"][0]["title"] = "Exits"
    return with_questions(content, yes_no(text="Are fire exits clear?"))


def from_ai(api, tenant, name="Fire safety walk", content=None):
    body = {"name": name, "origin": "ai", "content": content or ai_content()}
    return api.client.post(URL, json=body, headers=api.as_user(tenant))


def test_a_checklist_from_an_ai_draft_is_labelled_and_keeps_the_content(api, tenant, migrated_db):
    r = from_ai(api, tenant)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["aiDrafted"] is True
    assert out["questionCount"] == 1
    questions = draft(api, tenant, out["id"])["content"]["pages"][0]["sections"][0]["questions"]
    assert [q["text"] for q in questions] == ["Are fire exits clear?"]
    assert actions(migrated_db, tenant, out["id"]) == ["create_from_ai_draft"]
    listed = api.client.get(URL, headers=api.as_user(tenant)).json()["items"]
    assert [c["aiDrafted"] for c in listed if c["id"] == out["id"]] == [True]


def test_a_checklist_from_scratch_is_not_labelled(api, tenant):
    assert create(api, tenant)["aiDrafted"] is False


def test_saving_an_edit_clears_the_label(api, tenant):
    cid = from_ai(api, tenant).json()["id"]
    d = draft(api, tenant, cid)
    edited = with_questions(d["content"], yes_no(text="Are fire exits clear and signed?"))
    assert save(api, tenant, cid, d["revision"], edited).status_code == 200
    assert details(api, tenant, cid)["aiDrafted"] is False


def test_publishing_clears_the_label(api, tenant):
    cid = from_ai(api, tenant).json()["id"]
    r = publish(api, tenant, cid)
    assert r.status_code == 200, r.text
    assert r.json()["aiDrafted"] is False


def test_editing_details_only_keeps_the_label(api, tenant):
    cid = from_ai(api, tenant).json()["id"]
    r = api.client.put(f"{URL}/{cid}", json={"name": "Fire walk"}, headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    assert r.json()["aiDrafted"] is True


def test_content_needs_the_ai_origin_and_the_ai_origin_needs_content(api, tenant):
    no_content = api.client.post(
        URL, json={"name": "A", "origin": "ai"}, headers=api.as_user(tenant)
    )
    assert no_content.status_code == 422
    no_origin = api.client.post(
        URL, json={"name": "B", "content": ai_content()}, headers=api.as_user(tenant)
    )
    assert no_origin.status_code == 422
    other = api.client.post(
        URL,
        json={"name": "C", "origin": "import", "content": ai_content()},
        headers=api.as_user(tenant),
    )
    assert other.status_code == 422


def test_ai_content_with_a_condition_on_a_later_question_is_refused(api, tenant):
    content = ai_content()
    second = yes_no(text="Two")
    first = yes_no(
        text="One", condition={"questionId": second["id"], "anyOf": [second["options"][1]["id"]]}
    )
    content["pages"][0]["sections"][0]["questions"] = [first, second]
    r = from_ai(api, tenant, content=content)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "condition_order"


def test_an_ai_draft_needs_create_access_and_a_free_name(api, tenant):
    assert from_ai(api, tenant, name="Same").status_code == 201
    dup = from_ai(api, tenant, name="Same")
    assert dup.status_code == 409
    viewer = api.as_user(tenant, actions=[VIEW])
    body = {"name": "Other", "origin": "ai", "content": ai_content()}
    assert api.client.post(URL, json=body, headers=viewer).status_code == 403
