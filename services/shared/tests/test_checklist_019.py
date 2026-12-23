"""Question settings fields and publish rules (019 T1; FR-019-01, 02; AC-019-01, 02, 08)."""

from typing import Any

import pytest
from getaudits_shared.checklist import (
    Content,
    question_order,
    validate_for_publish,
    without_disabled,
)
from pydantic import ValidationError


def hid(n: int) -> str:
    return f"{n:032x}"


def yes_no(qid: int, base: int = 100, **extra) -> dict[str, Any]:
    return {
        "id": hid(qid),
        "type": "single-choice",
        "text": f"Question {qid}",
        "options": [
            {"id": hid(base + 1), "label": "Yes", "score": 1},
            {"id": hid(base + 2), "label": "No", "score": 0, "failed": True},
        ],
        **extra,
    }


def content(*questions: dict[str, Any], subsection=None) -> dict[str, Any]:
    section: dict[str, Any] = {"id": hid(2), "title": "Section", "questions": list(questions)}
    if subsection is not None:
        section["subsections"] = [subsection]
    return {"pages": [{"id": hid(1), "title": "Page", "sections": [section]}]}


def test_content_saved_before_019_gets_the_defaults():
    """AC-019-08: every question enabled, no picture, notify, action required or tags."""
    q = Content.model_validate(content(yes_no(10))).pages[0].sections[0].questions[0]
    assert q.enabled is True
    assert q.picture is None
    assert q.tag_ids == []
    assert q.notify_on_fail.user_ids == []
    assert q.notify_on_fail.role_ids == []
    assert q.action_required is False


def test_new_fields_round_trip_in_camel_case():
    raw = yes_no(
        10,
        enabled=False,
        picture={"key": "abc/def.png", "name": "Sink.png", "contentType": "image/png"},
        tagIds=[hid(500)],
        notifyOnFail={"userIds": [hid(600)], "roleIds": [hid(700)]},
        actionRequired=True,
    )
    dumped = Content.model_validate(content(raw)).model_dump(mode="json", by_alias=True)
    q = dumped["pages"][0]["sections"][0]["questions"][0]
    assert q["enabled"] is False
    assert q["picture"] == {"key": "abc/def.png", "name": "Sink.png", "contentType": "image/png"}
    assert q["tagIds"] == [hid(500)]
    assert q["notifyOnFail"] == {"userIds": [hid(600)], "roleIds": [hid(700)]}
    assert q["actionRequired"] is True


def test_text_questions_have_no_notify_or_action_settings():
    text = {"id": hid(11), "type": "text", "text": "Notes", "actionRequired": True}
    with pytest.raises(ValidationError):
        Content.model_validate(content(text))


@pytest.mark.parametrize(
    "extra",
    [
        {"tagIds": [f"{n:032x}" for n in range(11)]},
        {"notifyOnFail": {"userIds": [f"{n:032x}" for n in range(11)]}},
        {"notifyOnFail": {"roleIds": [f"{n:032x}" for n in range(6)]}},
        {"picture": {"key": "", "name": "a.png", "contentType": "image/png"}},
        {"picture": {"key": "k", "name": "a.gif", "contentType": "image/gif"}},
    ],
)
def test_limits_on_the_new_fields(extra):
    with pytest.raises(ValidationError):
        Content.model_validate(content(yes_no(10, **extra)))


def test_publish_copy_leaves_out_disabled_questions():
    """AC-019-01: a disabled question is not in the published version."""
    sub = {"id": hid(3), "title": "Sub", "questions": [yes_no(13, 400, enabled=False)]}
    draft = Content.model_validate(
        content(yes_no(10), yes_no(11, 200, enabled=False), yes_no(12, 300), subsection=sub)
    )
    published = without_disabled(draft)
    assert question_order(published) == [hid(10), hid(12)]
    # Containers stay, even when every question in them is off (plan A2).
    assert [s.id for s in published.pages[0].sections[0].subsections] == [hid(3)]
    # The draft itself keeps them.
    assert question_order(draft) == [hid(10), hid(11), hid(12), hid(13)]


def test_condition_on_a_disabled_question_is_refused_naming_both():
    """AC-019-02."""
    cond = {"questionId": hid(10), "anyOf": [hid(102)]}
    raw = content(yes_no(10, enabled=False), yes_no(11, 200, condition=cond))
    problems = validate_for_publish(Content.model_validate(raw))
    hits = [p for p in problems if p.code == "condition_on_disabled"]
    assert len(hits) == 1
    assert hits[0].question_id == hid(11)
    assert "Question 11" in hits[0].message and "Question 10" in hits[0].message


def test_a_disabled_question_may_depend_on_another_disabled_one():
    cond = {"questionId": hid(10), "anyOf": [hid(102)]}
    raw = content(yes_no(10, enabled=False), yes_no(11, 200, enabled=False, condition=cond))
    assert "condition_on_disabled" not in [
        p.code for p in validate_for_publish(Content.model_validate(raw))
    ]


def test_only_disabled_questions_cannot_publish():
    raw = content(yes_no(10, enabled=False))
    assert "no_questions" in [p.code for p in validate_for_publish(Content.model_validate(raw))]


def test_disabled_questions_are_not_checked_for_completeness():
    """A switched-off half-written question does not block publishing."""
    raw = content(yes_no(10), {"id": hid(11), "type": "single-choice", "enabled": False})
    assert validate_for_publish(Content.model_validate(raw)) == []
