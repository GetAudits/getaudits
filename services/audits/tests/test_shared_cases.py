"""Submit problems, percentages and ratings shared with `@getaudits/checklist` (005 T10; A15).

The audits run screen runs the same file, so what it shows before a submit is what the service
refuses (FR-005-17, AC-005-03, 04) and the rating it shows is the one the list records.
"""

import json
from pathlib import Path

import pytest
from getaudits_audits.answers import percentage, rating
from getaudits_audits.submit import problems
from getaudits_shared.checklist import Content, marks

CASES = Path(__file__).parents[3] / "web" / "packages" / "checklist" / "tests" / "submitCases.json"
MARKS = json.loads(CASES.with_name("marksCases.json").read_text(encoding="utf-8"))
DATA = json.loads(CASES.read_text(encoding="utf-8"))
CONTENT = Content.model_validate(DATA["content"])


@pytest.mark.parametrize("case", DATA["cases"], ids=lambda c: c["name"])
def test_submit_problems_match_the_shared_cases(case: dict) -> None:
    answers = {q: {"value": v} for q, v in case["answers"].items()}
    for q, note in case["notes"].items():
        answers.setdefault(q, {"value": None})["note"] = note
    assert problems(CONTENT, answers, case["photos"], case["pending"]) == case["problems"]


def test_percentages_and_ratings_match_the_shared_cases() -> None:
    for total, maximum, expected in DATA["percentages"]:
        assert percentage(total, maximum) == expected
    for value, expected in DATA["ratings"]:
        assert rating(value) == expected


@pytest.mark.parametrize("case", MARKS["cases"], ids=lambda c: c["name"])
def test_marks_match_the_shared_cases(case: dict) -> None:
    """023 FR-023-05: the strip reads the same from the service and in the browser."""
    assert marks(Content.model_validate(MARKS["content"]), case["answers"]) == case["marks"]
