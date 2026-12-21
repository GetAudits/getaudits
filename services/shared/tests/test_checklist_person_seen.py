"""The checklist's person seen setting (009 FR-009-26, plan A13)."""

import pytest
from getaudits_shared.checklist import Content
from pydantic import ValidationError


def hid(n: int) -> str:
    return f"{n:032x}"


SECTION = {"id": hid(2), "title": "Section", "questions": []}
PAGES = [{"id": hid(1), "title": "Page", "sections": [SECTION]}]


def test_content_saved_before_the_setting_reads_as_off():
    parsed = Content.model_validate({"pages": PAGES})
    assert parsed.person_seen == "off"
    assert parsed.model_dump(by_alias=True)["personSeen"] == "off"


@pytest.mark.parametrize("value", ["off", "optional", "required"])
def test_each_setting_is_kept(value):
    parsed = Content.model_validate({"personSeen": value, "pages": PAGES})
    assert parsed.person_seen == value
    assert Content.model_validate(parsed.model_dump(by_alias=True)).person_seen == value


@pytest.mark.parametrize("value", ["always", "", None, True])
def test_other_values_are_refused(value):
    with pytest.raises(ValidationError):
        Content.model_validate({"personSeen": value, "pages": PAGES})
