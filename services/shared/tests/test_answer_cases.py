"""Answer checks shared with `@getaudits/checklist` (005 T13; BR-005-05).

The audits run screen checks answers with the same rules before it saves them, so a save is never
refused for an answer the screen accepted.
"""

import json
from pathlib import Path

import pytest
from getaudits_shared.checklist import AnswerError, Content, validate_answer, walk

CASES = Path(__file__).parents[3] / "web" / "packages" / "checklist" / "tests" / "answerCases.json"
DATA = json.loads(CASES.read_text(encoding="utf-8"))
QUESTIONS = {p.question.id: p.question for p in walk(Content.model_validate(DATA["content"]))}


@pytest.mark.parametrize(
    "case", DATA["cases"], ids=lambda c: f"{c['questionId'][-2:]}-{c['value']!r}"
)
def test_answer_checks_match_the_shared_cases(case: dict) -> None:
    try:
        validate_answer(QUESTIONS[case["questionId"]], case["value"])
        code = None
    except AnswerError as exc:
        code = exc.code
    assert code == case["code"]
