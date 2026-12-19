"""Custom fields (FR-002-37 to 39)."""

import math
import re
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from getaudits_platform.schemas.base import ApiModel

FieldType = Literal["text", "number", "email", "single_choice", "multi_choice"]
CHOICE_TYPES = ("single_choice", "multi_choice")
FieldName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Option = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CustomFieldIn(ApiModel):
    field_name: FieldName = Field(description="Unique in the tenant")
    display_name: Label | None = Field(default=None, description="Blank shows the field name")
    field_type: FieldType
    options: Annotated[list[Option], Field(default_factory=list, max_length=100)]
    default_value: str | list[str] | None = Field(
        default=None, description="A list for multiple choice, otherwise text"
    )
    mandatory: bool = False
    show_in_app: bool = True

    @model_validator(mode="after")
    def _fits_type(self) -> Self:
        choice = self.field_type in CHOICE_TYPES
        if choice and not self.options:
            raise ValueError("A list field needs at least one option")
        if not choice and self.options:
            raise ValueError("Only list fields have options")
        if len(set(self.options)) != len(self.options):
            raise ValueError("Options must be different from each other")
        value = self.default_value
        if value in (None, "", []):
            self.default_value = None
            return self
        if self.field_type == "multi_choice":
            if not isinstance(value, list) or any(v not in self.options for v in value):
                raise ValueError("The default must be options of this field")
            return self
        if not isinstance(value, str):
            raise ValueError("The default must be text for this type")
        if self.field_type == "single_choice" and value not in self.options:
            raise ValueError("The default must be one of the options")
        if self.field_type == "number":
            try:
                number = float(value)
            except ValueError:
                raise ValueError("The default must be a number") from None
            if not math.isfinite(number):
                raise ValueError("The default must be a number")
        if self.field_type == "email" and not EMAIL.match(value):
            raise ValueError("The default must be an email address")
        return self


class AssociationRef(ApiModel):
    id: str
    name: str


class CustomFieldOut(ApiModel):
    id: str
    field_name: str
    display_name: str | None
    label: str = Field(description="Display name, or the field name when it is blank")
    field_type: str
    options: list[str]
    default_value: str | list[str] | None
    mandatory: bool
    show_in_app: bool
    status: int = Field(description="1 active, 2 archived")
    created_at: datetime
    updated_at: datetime
    associations: list[AssociationRef] = Field(
        default_factory=list,
        description="Active associations asking this field; empty without association access",
    )
