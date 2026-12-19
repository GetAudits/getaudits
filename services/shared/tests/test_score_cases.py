"""Scoring cases shared with the forms remote's preview (003 T15; BR-003-04, AC-003-10).

The remote runs the same file through its TypeScript scoring, so the preview and the service agree.
"""

import json
from pathlib import Path

import pytest
from getaudits_shared.checklist import Content, score, walk

CASES = Path(__file__).parents[3] / "web" / "remotes" / "forms" / "tests" / "scoreCases.json"
DATA = json.loads(CASES.read_text(encoding="utf-8"))
CONTENT = Content.model_validate(DATA["content"])


@pytest.mark.parametrize("case", DATA["cases"], ids=lambda c: c["name"])
def test_service_scoring_matches_the_shared_cases(case: dict) -> None:
    assert score(CONTENT, case["answers"]) == (case["score"], case["max"])


def test_cases_cover_every_question() -> None:
    ids = {p.question.id for p in walk(CONTENT)}
    seen = {q for case in DATA["cases"] for q in case["visible"]}
    assert ids == seen
