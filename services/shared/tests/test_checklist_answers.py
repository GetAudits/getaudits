"""Answer checks, visibility and failed answers for audits (005 plan A5; BR-005-05; FR-005-10)."""

import pytest
from getaudits_shared.checklist import (
    AnswerError,
    Content,
    failed_questions,
    validate_answer,
    visible_questions,
)

YES, NO, NA = "a" * 32, "b" * 32, "c" * 32
Q_CHOICE, Q_FOLLOW, Q_MULTI = "1" * 32, "2" * 32, "3" * 32
Q_NUM, Q_TEXT, Q_EMAIL, Q_PHONE = "4" * 32, "5" * 32, "6" * 32, "7" * 32
Q_RATE, Q_SLIDE, Q_DATE, Q_TIME, Q_DT = "8" * 32, "9" * 32, "d" * 32, "e" * 32, "f" * 32
M1, M2, M3 = "0" * 31 + "1", "0" * 31 + "2", "0" * 31 + "3"


def _options() -> list[dict]:
    return [
        {"id": YES, "label": "Yes", "score": 1},
        {"id": NO, "label": "No", "score": 0, "failed": True, "requirePhoto": True},
        {"id": NA, "label": "N/A", "na": True},
    ]


CONTENT = Content.model_validate(
    {
        "scoring": True,
        "pages": [
            {
                "id": "0" * 30 + "aa",
                "title": "Page",
                "sections": [
                    {
                        "id": "0" * 30 + "bb",
                        "title": "Section",
                        "questions": [
                            {"id": Q_CHOICE, "type": "single-choice", "options": _options()},
                            {
                                "id": Q_FOLLOW,
                                "type": "text",
                                "required": True,
                                "condition": {"questionId": Q_CHOICE, "anyOf": [NO]},
                            },
                            {
                                "id": Q_MULTI,
                                "type": "multiple-choice",
                                "maxSelections": 2,
                                "options": [
                                    {"id": M1, "label": "One", "score": 1},
                                    {"id": M2, "label": "Two", "score": 1},
                                    {"id": M3, "label": "Three", "score": 1},
                                ],
                            },
                            {
                                "id": Q_NUM,
                                "type": "number",
                                "format": "integer",
                                "min": 0,
                                "max": 10,
                            },
                            {"id": Q_TEXT, "type": "text", "maxLength": 5},
                            {"id": Q_EMAIL, "type": "email"},
                            {"id": Q_PHONE, "type": "phone"},
                            {"id": Q_RATE, "type": "rating", "scale": 5},
                            {"id": Q_SLIDE, "type": "slider", "min": 0, "max": 10, "step": 0.5},
                            {"id": Q_DATE, "type": "datetime", "mode": "date"},
                            {"id": Q_TIME, "type": "datetime", "mode": "time"},
                            {"id": Q_DT, "type": "datetime", "mode": "datetime"},
                        ],
                    }
                ],
            }
        ],
    }
)
BY_ID = {q.id: q for q in visible_questions(CONTENT, {Q_CHOICE: [NO]})}


@pytest.mark.parametrize(
    ("question", "value"),
    [
        (Q_CHOICE, [YES]),
        (Q_MULTI, [M1, M3]),
        (Q_MULTI, []),
        (Q_NUM, 7),
        (Q_TEXT, "short"),
        (Q_EMAIL, "someone@example.test"),
        (Q_PHONE, "+44 20 7946 0000"),
        (Q_RATE, 5),
        (Q_SLIDE, 2.5),
        (Q_DATE, "2027-01-11"),
        (Q_TIME, "09:30"),
        (Q_DT, "2027-01-11T09:30"),
    ],
)
def test_valid_answers_pass(question: str, value: object) -> None:
    validate_answer(BY_ID[question], value)


@pytest.mark.parametrize(
    ("question", "value", "code"),
    [
        (Q_CHOICE, [YES, NO], "too_many"),
        (Q_CHOICE, ["f" * 31 + "0"], "unknown_option"),
        (Q_CHOICE, YES, "wrong_type"),
        (Q_MULTI, [M1, M2, M3], "too_many"),
        (Q_MULTI, [M1, M1], "duplicate_option"),
        (Q_NUM, 11, "out_of_range"),
        (Q_NUM, 2.5, "not_integer"),
        (Q_NUM, True, "wrong_type"),
        (Q_TEXT, "too long", "too_long"),
        (Q_EMAIL, "not an email", "invalid_email"),
        (Q_PHONE, "call me", "invalid_phone"),
        (Q_RATE, 6, "out_of_range"),
        (Q_RATE, 2.5, "not_integer"),
        (Q_SLIDE, 2.3, "off_step"),
        (Q_SLIDE, 11, "out_of_range"),
        (Q_DATE, "2027-02-30", "invalid_date"),
        (Q_TIME, "25:00", "invalid_date"),
        (Q_DT, "yesterday", "invalid_date"),
    ],
)
def test_invalid_answers_name_the_problem(question: str, value: object, code: str) -> None:
    with pytest.raises(AnswerError) as caught:
        validate_answer(BY_ID[question], value)
    assert caught.value.code == code


def test_conditional_question_follows_the_answer() -> None:
    assert Q_FOLLOW in {q.id for q in visible_questions(CONTENT, {Q_CHOICE: [NO]})}
    assert Q_FOLLOW not in {q.id for q in visible_questions(CONTENT, {Q_CHOICE: [YES]})}
    assert Q_FOLLOW not in {q.id for q in visible_questions(CONTENT, {})}


def test_failed_answers_are_the_visible_failed_options() -> None:
    assert failed_questions(CONTENT, {Q_CHOICE: [NO]}) == [Q_CHOICE]
    assert failed_questions(CONTENT, {Q_CHOICE: [YES]}) == []
