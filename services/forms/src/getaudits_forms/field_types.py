"""Field types and answer presets (003 FR-003-12, 14, 15; research R1, R2).

The ten types and their order follow the live builder's palette and field-type list. Presets are
the recorded answer sets; their scores and failed answers are this build's defaults, which the
author can change.
"""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)


class FieldType(_Model):
    code: str
    name: str
    description: str
    choice: bool = False
    numeric: bool = False


class PresetOption(_Model):
    label: str
    score: float | None
    failed: bool = False
    na: bool = False
    colour: str = "grey"


class Preset(_Model):
    name: str
    options: tuple[PresetOption, ...]


FIELD_TYPES: tuple[FieldType, ...] = (
    FieldType(code="datetime", name="Date and time", description="Date, date and time, or time"),
    FieldType(code="dropdown", name="Dropdown", description="Choose one from a list", choice=True),
    FieldType(code="email", name="Email", description="An email address"),
    FieldType(
        code="multiple-choice",
        name="Multiple choice",
        description="Choose several from a list",
        choice=True,
    ),
    FieldType(code="number", name="Number", description="A numeric value", numeric=True),
    FieldType(code="phone", name="Phone", description="A phone number"),
    FieldType(code="rating", name="Rating", description="Stars, faces or a scale", numeric=True),
    FieldType(code="slider", name="Slider", description="A value on a range", numeric=True),
    FieldType(code="text", name="Text", description="Short or long text"),
    FieldType(
        code="single-choice",
        name="Single choice",
        description="Choose one, as buttons or radio",
        choice=True,
    ),
)
BY_CODE = {t.code: t for t in FIELD_TYPES}
CHOICE_TYPES = frozenset(t.code for t in FIELD_TYPES if t.choice)
NUMERIC_TYPES = frozenset(t.code for t in FIELD_TYPES if t.numeric)

COLOURS = ("green", "red", "amber", "blue", "purple", "grey")

PRESETS: tuple[Preset, ...] = (
    Preset(
        name="Yes / No / N/A",
        options=(
            PresetOption(label="Yes", score=1, colour="green"),
            PresetOption(label="No", score=0, failed=True, colour="red"),
            PresetOption(label="N/A", score=None, na=True),
        ),
    ),
    Preset(
        name="Acceptable / Unacceptable / N/A",
        options=(
            PresetOption(label="Acceptable", score=1, colour="green"),
            PresetOption(label="Unacceptable", score=0, failed=True, colour="red"),
            PresetOption(label="N/A", score=None, na=True),
        ),
    ),
    Preset(
        name="Compliant / Low / Medium / High",
        options=(
            PresetOption(label="Compliant", score=3, colour="green"),
            PresetOption(label="Low", score=2, colour="blue"),
            PresetOption(label="Medium", score=1, colour="amber"),
            PresetOption(label="High", score=0, failed=True, colour="red"),
        ),
    ),
    Preset(
        name="1 to 5",
        options=tuple(PresetOption(label=str(n), score=n, colour="blue") for n in range(1, 6)),
    ),
)
