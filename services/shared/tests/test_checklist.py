"""Checklist content: limits, publish rules, conditions and scoring (003 T6; BR-003-02 to 06)."""

from typing import Any

import pytest
from getaudits_shared.checklist import (
    Content,
    counts,
    max_score,
    move_problems,
    question_order,
    score,
    validate_for_publish,
    visible,
)
from getaudits_shared.field_types import FIELD_TYPES, PRESETS
from pydantic import ValidationError


def hid(n: int) -> str:
    return f"{n:032x}"


def option(n: int, label: str, score_: float | None = 1, **extra) -> dict[str, Any]:
    return {"id": hid(n), "label": label, "score": score_, **extra}


def yes_no(qid: int, base: int = 100, **extra) -> dict[str, Any]:
    return {
        "id": hid(qid),
        "type": "single-choice",
        "text": f"Question {qid}",
        "options": [
            option(base + 1, "Yes", 1),
            option(base + 2, "No", 0, failed=True),
            option(base + 3, "N/A", None, na=True),
        ],
        **extra,
    }


def content(*questions: dict[str, Any], scoring: bool = True, subsection=None) -> dict[str, Any]:
    section: dict[str, Any] = {"id": hid(2), "title": "Section", "questions": list(questions)}
    if subsection is not None:
        section["subsections"] = [subsection]
    return {"scoring": scoring, "pages": [{"id": hid(1), "title": "Page", "sections": [section]}]}


def codes(raw: dict[str, Any]) -> list[str]:
    return [p.code for p in validate_for_publish(Content.model_validate(raw))]


def test_ten_field_types_as_recorded():
    assert [t.code for t in FIELD_TYPES] == [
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


def test_presets_are_the_recorded_answer_sets():
    assert [p.name for p in PRESETS] == [
        "Yes / No / N/A",
        "Acceptable / Unacceptable / N/A",
        "Compliant / Low / Medium / High",
        "1 to 5",
    ]
    yes_no_preset = PRESETS[0]
    assert [o.label for o in yes_no_preset.options] == ["Yes", "No", "N/A"]
    assert [o.failed for o in yes_no_preset.options] == [False, True, False]
    assert yes_no_preset.options[2].na


def test_good_content_has_no_problems_and_counts():
    raw = content(yes_no(10), yes_no(11, base=200))
    parsed = Content.model_validate(raw)
    assert validate_for_publish(parsed) == []
    assert counts(parsed) == (2, 1)
    assert max_score(parsed) == 2


def test_empty_draft_cannot_publish():
    assert codes(content()) == ["no_questions"]


def test_question_text_is_required_to_publish():
    assert codes(content(yes_no(10, text=" "))) == ["empty_text"]


def test_choice_needs_two_real_options():
    q = yes_no(10)
    q["options"] = [option(101, "Yes"), option(103, "N/A", None, na=True)]
    assert codes(content(q)) == ["too_few_options"]


def test_option_labels_are_unique_in_a_question():
    q = yes_no(10)
    q["options"][1]["label"] = "yes"
    assert codes(content(q)) == ["duplicate_option_label"]


def test_scores_are_needed_only_when_scoring_is_on():
    q = yes_no(10)
    q["options"][0]["score"] = None
    assert codes(content(q)) == ["missing_score"]
    assert codes(content(q, scoring=False)) == []


@pytest.mark.parametrize("bad", [-1, 101])
def test_scores_are_between_0_and_100(bad):
    q = yes_no(10)
    q["options"][0]["score"] = bad
    with pytest.raises(ValidationError):
        Content.model_validate(content(q))


def test_multiple_choice_selection_limits():
    q = {
        "id": hid(10),
        "type": "multiple-choice",
        "text": "Which?",
        "minSelections": 3,
        "maxSelections": 2,
        "options": [option(101, "A"), option(102, "B")],
    }
    assert "bad_selection_range" in codes(content(q))


@pytest.mark.parametrize(
    "q",
    [
        {"type": "number", "min": 5, "max": 5},
        {"type": "slider", "min": 0, "max": 10, "step": 0},
        {"type": "slider", "min": 0, "max": 10, "step": 20},
        {"type": "slider", "min": 0, "max": 10, "step": 1, "default": 11},
        {"type": "number", "min": 0, "max": 10, "default": -1},
    ],
)
def test_ranges_must_make_sense(q):
    q = {"id": hid(10), "text": "How much?", **q}
    assert codes(content(q)) == ["bad_range"]


def test_rating_labels_fit_the_scale():
    q = {
        "id": hid(10),
        "type": "rating",
        "text": "Rate",
        "scale": 3,
        "labels": ["a", "b", "c", "d"],
    }
    assert codes(content(q)) == ["bad_range"]


def test_type_settings_are_checked_on_save():
    with pytest.raises(ValidationError):
        Content.model_validate(content({"id": hid(10), "type": "rating", "text": "R", "scale": 7}))
    with pytest.raises(ValidationError):
        Content.model_validate(content({"id": hid(10), "type": "teleport", "text": "?"}))
    with pytest.raises(ValidationError):
        Content.model_validate(
            content({"id": hid(10), "type": "datetime", "text": "When", "mode": "week"})
        )


def test_links_are_https_and_at_most_five():
    link = {"label": "Guide", "url": "https://example.test/guide"}
    Content.model_validate(content(yes_no(10, links=[link] * 5)))
    with pytest.raises(ValidationError):
        Content.model_validate(content(yes_no(10, links=[link] * 6)))
    with pytest.raises(ValidationError):
        Content.model_validate(content(yes_no(10, links=[{"label": "x", "url": "http://a.test"}])))


def test_limits_per_draft():
    with pytest.raises(ValidationError):
        Content.model_validate(content(yes_no(10, defaultComments=["ok"] * 21)))
    with pytest.raises(ValidationError):
        Content.model_validate(content(yes_no(10, text="x" * 2001)))
    with pytest.raises(ValidationError):
        Content.model_validate(
            {"pages": [{"id": f"{n:032x}", "title": "", "sections": []} for n in range(51)]}
        )


def test_ids_are_unique_across_the_document():
    assert "duplicate_id" in codes(content(yes_no(10), yes_no(10, base=200)))


def test_condition_must_point_back_to_an_existing_answer():
    first = yes_no(10)
    later = yes_no(11, base=200, condition={"questionId": hid(10), "anyOf": [hid(102)]})
    assert codes(content(first, later)) == []
    forward = yes_no(10, condition={"questionId": hid(11), "anyOf": [hid(202)]})
    assert codes(content(forward, yes_no(11, base=200))) == ["condition_not_earlier"]
    unknown = yes_no(11, base=200, condition={"questionId": hid(10), "anyOf": [hid(999)]})
    assert codes(content(first, unknown)) == ["condition_unknown_answer"]
    missing = yes_no(11, base=200, condition={"questionId": hid(77), "anyOf": [hid(102)]})
    assert codes(content(first, missing)) == ["condition_unknown_question"]


def test_compare_conditions_only_on_numeric_questions():
    number = {"id": hid(10), "type": "number", "text": "Temperature"}
    after = yes_no(
        11, base=200, condition={"questionId": hid(10), "compare": {"op": "gt", "value": 8}}
    )
    assert codes(content(number, after)) == []
    wrong = yes_no(
        11, base=200, condition={"questionId": hid(10), "compare": {"op": "gt", "value": 1}}
    )
    assert codes(content(yes_no(10), wrong)) == ["condition_bad_type"]
    with pytest.raises(ValidationError):
        Content.model_validate(
            content(number, yes_no(11, base=200, condition={"questionId": hid(10)}))
        )


def test_reading_order_includes_subsections_after_their_section():
    sub = {"id": hid(3), "title": "Sub", "questions": [yes_no(12, base=300)]}
    parsed = Content.model_validate(content(yes_no(10), yes_no(11, base=200), subsection=sub))
    assert question_order(parsed) == [hid(10), hid(11), hid(12)]
    assert counts(parsed) == (3, 2)


def test_moves_that_break_conditions_name_the_question():
    """AC-003-05: moving A after B, when B depends on A, is refused with B named."""
    a = yes_no(10)
    b = yes_no(11, base=200, condition={"questionId": hid(10), "anyOf": [hid(102)]})
    moved = Content.model_validate(content(b, a))
    problems = move_problems(moved)
    assert [(p.code, p.question_id) for p in problems] == [("condition_not_earlier", hid(11))]


def test_score_and_maximum():
    """BR-003-04 and AC-003-10: N/A and hidden questions count for neither."""
    a = yes_no(10)
    b = yes_no(11, base=200, condition={"questionId": hid(10), "anyOf": [hid(102)]})
    parsed = Content.model_validate(content(a, b))
    assert score(parsed, {hid(10): [hid(101)]}) == (1, 1)  # b hidden
    assert score(parsed, {hid(10): [hid(102)], hid(11): [hid(201)]}) == (1, 2)
    assert score(parsed, {hid(10): [hid(102)], hid(11): [hid(203)]}) == (0, 1)  # b N/A
    assert score(parsed, {}) == (0, 1)


def test_multiple_choice_maximum_is_the_best_allowed_selection():
    q = {
        "id": hid(10),
        "type": "multiple-choice",
        "text": "Which?",
        "maxSelections": 2,
        "options": [option(101, "A", 5), option(102, "B", 3), option(103, "C", 4)],
    }
    parsed = Content.model_validate(content(q))
    assert max_score(parsed) == 9
    assert score(parsed, {hid(10): [hid(101), hid(102)]}) == (8, 9)


def test_scoring_off_scores_nothing():
    parsed = Content.model_validate(content(yes_no(10), scoring=False))
    assert max_score(parsed) == 0
    assert score(parsed, {hid(10): [hid(101)]}) == (0, 0)


def test_starter_has_one_page_one_section_and_fresh_ids():
    from getaudits_shared.checklist import counts, starter

    a, b = starter(), starter()
    assert counts(a) == (0, 1)
    assert a.pages[0].id != b.pages[0].id
    assert a.pages[0].sections[0].id != b.pages[0].sections[0].id


def test_section_scores_split_the_total_by_top_level_section():
    """006 T19 (FR-006-25): actual and target per section; subsections count in their section;
    hidden and N/A questions count for neither, as in the total."""
    from getaudits_shared.checklist import section_scores

    a = yes_no(10)
    sub = {"id": hid(3), "title": "Sub", "questions": [yes_no(11, base=200)]}
    second = {
        "id": hid(4),
        "title": "Second",
        "questions": [
            yes_no(12, base=300, condition={"questionId": hid(10), "anyOf": [hid(102)]}),
            yes_no(13, base=400),
        ],
    }
    raw = content(a, subsection=sub)
    raw["pages"][0]["sections"].append(second)
    parsed = Content.model_validate(raw)
    answers = {hid(10): [hid(101)], hid(11): [hid(202)], hid(13): [hid(403)]}
    found = [(s.section_id, s.title, s.score, s.max_score) for s in section_scores(parsed, answers)]
    # Section: a (1 of 1) and the subsection's question (0 of 1); Second: 12 hidden, 13 N/A.
    assert found == [(hid(2), "Section", 1, 2), (hid(4), "Second", 0, 0)]
    assert sum(s.score for s in section_scores(parsed, answers)) == score(parsed, answers)[0]


def test_section_scores_are_empty_when_scoring_is_off():
    from getaudits_shared.checklist import section_scores

    parsed = Content.model_validate(content(yes_no(10), scoring=False))
    assert section_scores(parsed, {hid(10): [hid(101)]}) == []


@pytest.mark.parametrize(
    ("total", "maximum", "expected"),
    [(1, 3, 33.3), (2, 3, 66.7), (1, 8, 12.5), (0, 4, 0.0), (4, 4, 100.0), (1, 0, None)],
)
def test_percentage_is_one_decimal_half_up(total, maximum, expected):
    from getaudits_shared.checklist import percentage

    assert percentage(total, maximum) == expected


def test_question_result_counts_one_answer_as_the_score_does():
    """007 T8: analytics answer facts use the same rules as `score` and `failed_questions`."""
    from getaudits_shared.checklist import Content, QuestionResult, question_result, walk

    doc = Content.model_validate(content(yes_no(10), {"id": hid(20), "type": "text", "text": "T"}))
    choice, text = (p.question for p in walk(doc))
    assert question_result(choice, [hid(101)]) == QuestionResult(1.0, 1.0, False, False)
    assert question_result(choice, [hid(102)]) == QuestionResult(0.0, 1.0, True, False)
    assert question_result(choice, [hid(103)]) == QuestionResult(None, None, False, True)
    assert question_result(choice, [hid(101)], scoring=False) == QuestionResult(
        None, None, False, False
    )
    assert question_result(text, "free text") == QuestionResult(None, None, False, False)


def test_visible_leaves_out_questions_whose_condition_is_not_met():
    """011 T6: the public API lists only the questions shown for the answers."""
    first = yes_no(10)
    follow = yes_no(11, base=200, condition={"questionId": hid(10), "anyOf": [hid(102)]})
    doc = Content.model_validate(content(first, follow, yes_no(12, base=300)))
    shown = [p.question.id for p in visible(doc, {hid(10): [hid(101)]})]
    assert shown == [hid(10), hid(12)]
    shown = [p.question.id for p in visible(doc, {hid(10): [hid(102)]})]
    assert shown == [hid(10), hid(11), hid(12)]
