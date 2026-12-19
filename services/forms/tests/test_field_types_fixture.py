"""The forms remote's test fake serves the field types this service returns (003 T14)."""

import json
from pathlib import Path

from getaudits_forms.routes.library import FIELD_TYPES_OUT

FIXTURE = Path(__file__).parents[3] / "web" / "remotes" / "forms" / "tests" / "fieldTypes.json"


def test_remote_fixture_matches_the_service() -> None:
    served = FIELD_TYPES_OUT.model_dump(mode="json", by_alias=True)
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == served, (
        "Regenerate web/remotes/forms/tests/fieldTypes.json from FIELD_TYPES_OUT"
    )
