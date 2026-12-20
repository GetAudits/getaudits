"""Checklist kind and incident roles (007 FR-007-34, plan A10)."""

from typing import Any

import pytest
from getaudits_shared.checklist import Content, validate_for_publish
from pydantic import ValidationError


def hid(n: int) -> str:
    return f"{n:032x}"


def yes_no(qid: int, base: int) -> dict[str, Any]:
    return {
        "id": hid(qid),
        "type": "single-choice",
        "text": f"Question {qid}",
        "options": [
            {"id": hid(base + 1), "label": "Yes", "score": 1},
            {"id": hid(base + 2), "label": "No", "score": 0, "failed": True},
        ],
    }


def content(*questions: dict[str, Any]) -> dict[str, Any]:
    section = {"id": hid(2), "title": "Section", "questions": list(questions)}
    return {"pages": [{"id": hid(1), "title": "Page", "sections": [section]}]}


def codes(raw: dict[str, Any]) -> list[str]:
    return [p.code for p in validate_for_publish(Content.model_validate(raw))]


def incident(*questions: dict[str, Any]) -> dict[str, Any]:
    return {**content(*questions), "kind": "incident"}


def role(qid: int, name: str | None, type_: str = "single-choice") -> dict[str, Any]:
    q = yes_no(qid, base=qid * 10)
    q["type"] = type_
    if name is not None:
        q["incidentRole"] = name
    return q


def test_old_content_is_an_audit_checklist_with_no_roles():
    parsed = Content.model_validate(content(yes_no(10, 100)))
    assert parsed.kind == "audit"
    assert parsed.pages[0].sections[0].questions[0].incident_role is None


def test_incident_checklist_keeps_its_roles():
    raw = incident(role(10, "category"), role(11, "severity", "dropdown"), role(12, None))
    parsed = Content.model_validate(raw)
    roles = [q.incident_role for q in parsed.pages[0].sections[0].questions]
    assert parsed.kind == "incident"
    assert roles == ["category", "severity", None]
    assert parsed.model_dump(by_alias=True)["kind"] == "incident"


def test_a_role_on_an_audit_checklist_is_refused():
    with pytest.raises(ValidationError, match="only an incident checklist"):
        Content.model_validate(content(role(10, "category")))


def test_each_role_is_used_once():
    with pytest.raises(ValidationError, match="severity is used by more than one question"):
        Content.model_validate(incident(role(10, "severity"), role(11, "severity")))


def test_a_role_on_a_question_that_is_not_single_choice_or_dropdown_is_refused():
    with pytest.raises(ValidationError):
        Content.model_validate(incident(role(10, "category", "multiple-choice")))
    text = {"id": hid(10), "type": "text", "text": "Where", "incidentRole": "category"}
    with pytest.raises(ValidationError):
        Content.model_validate(incident(text))


def test_an_unknown_role_is_refused():
    with pytest.raises(ValidationError):
        Content.model_validate(incident(role(10, "weather")))


def test_publishing_an_incident_checklist_needs_a_category_question():
    assert "incident_category_missing" in codes(incident(role(10, "severity")))
    assert "incident_category_missing" not in codes(incident(role(10, "category")))


def test_audit_checklists_publish_without_a_category():
    assert "incident_category_missing" not in codes(content(yes_no(10, 100)))
