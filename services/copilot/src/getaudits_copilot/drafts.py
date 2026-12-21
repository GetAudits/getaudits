"""AI checklist drafts (feature 010 T4; FR-010-06, 16; AC-010-02, 06; plan A5).

The model answers in a reduced draft shape (`DRAFT_SCHEMA`, structured outputs): pages, sections
and questions with the 003 field types and their few settings that matter for a first draft. The
service turns it into checklist content with new ids (`to_content`), so the model never makes ids,
and then holds it to the same checks forms uses: the content model and its limits, the publish
checks (`validate_for_publish`) and the wording rules (`getaudits_shared.wording`). Answers that
fail are marked failed and need a comment, as FR-010-06 asks.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from getaudits_shared.checklist import Content, counts, validate_for_publish
from getaudits_shared.field_types import CHOICE_TYPES
from getaudits_shared.ids import new_id
from getaudits_shared.wording import texts, wording_problems
from pydantic import ValidationError

from getaudits_copilot.model import ModelReply

QUESTION_TYPES = (
    "single-choice",
    "multiple-choice",
    "dropdown",
    "text",
    "number",
    "datetime",
    "rating",
    "slider",
    "email",
    "phone",
)
COLOURS = ("green", "red", "amber", "blue", "purple", "grey")


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_OPTION = _object(
    {
        "label": {"type": "string"},
        "colour": {"type": "string", "enum": list(COLOURS)},
        "score": {"type": ["number", "null"]},
        "failed": {"type": "boolean"},
        "na": {"type": "boolean"},
    }
)
_QUESTION = _object(
    {
        "type": {"type": "string", "enum": list(QUESTION_TYPES)},
        "text": {"type": "string"},
        "help": {"type": "string"},
        "required": {"type": "boolean"},
        "options": {"type": "array", "items": _OPTION},
        "unit": {"type": "string"},
    }
)
_SECTION = _object(
    {"title": {"type": "string"}, "questions": {"type": "array", "items": _QUESTION}}
)
_PAGE = _object({"title": {"type": "string"}, "sections": {"type": "array", "items": _SECTION}})
DRAFT_SCHEMA: dict[str, Any] = _object(
    {
        "name": {"type": "string"},
        "description": {"type": "string"},
        "scoring": {"type": "boolean"},
        "pages": {"type": "array", "items": _PAGE},
    }
)

MAX_NAME = 120
MAX_DESCRIPTION = 500


@dataclass(frozen=True)
class Draft:
    name: str
    description: str
    content: Content

    @property
    def question_count(self) -> int:
        return counts(self.content)[0]


class DraftError(ValueError):
    """The model's draft broke a rule; `problems` say which, for the one retry."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def _question(raw: dict[str, Any]) -> dict[str, Any]:
    kind = raw.get("type")
    q: dict[str, Any] = {
        "id": new_id(),
        "type": kind,
        "text": str(raw.get("text", "")).strip(),
        "help": str(raw.get("help", "")).strip(),
        "required": bool(raw.get("required", False)),
    }
    if kind in CHOICE_TYPES:
        q["options"] = [
            {
                "id": new_id(),
                "label": str(o.get("label", "")).strip(),
                "colour": o.get("colour") if o.get("colour") in COLOURS else "grey",
                "score": None if o.get("na") else o.get("score"),
                "failed": bool(o.get("failed")),
                # FR-010-06: a failed answer asks for a comment.
                "requireComment": bool(o.get("failed")),
                "na": bool(o.get("na")),
            }
            for o in raw.get("options") or []
        ]
    if kind in ("number", "slider") and raw.get("unit"):
        q["unit"] = str(raw["unit"]).strip()[:20]
    return q


def to_content(raw: dict[str, Any]) -> Draft:
    """The draft as checklist content with new ids; DraftError if it breaks a rule."""
    problems: list[str] = []
    try:
        content = Content.model_validate(
            {
                "scoring": bool(raw.get("scoring", True)),
                "pages": [
                    {
                        "id": new_id(),
                        "title": str(p.get("title", "")).strip(),
                        "sections": [
                            {
                                "id": new_id(),
                                "title": str(s.get("title", "")).strip(),
                                "questions": [_question(q) for q in s.get("questions") or []],
                            }
                            for s in p.get("sections") or []
                        ],
                    }
                    for p in raw.get("pages") or []
                ],
            }
        )
    except (ValidationError, AttributeError, TypeError) as exc:
        raise DraftError([f"the draft does not fit the checklist shape: {exc}"[:500]]) from exc
    problems += [f"{p.code}: {p.message}" for p in validate_for_publish(content)]
    name = str(raw.get("name", "")).strip()
    description = str(raw.get("description", "")).strip()
    if not name:
        problems.append("the draft needs a name")
    if len(name) > MAX_NAME:
        problems.append(f"the name is longer than {MAX_NAME} characters")
    if len(description) > MAX_DESCRIPTION:
        problems.append(f"the description is longer than {MAX_DESCRIPTION} characters")
    problems += [message for _, message in wording_problems(texts(raw))]
    if problems:
        raise DraftError(problems)
    return Draft(name, description, content)


def parse(text: str) -> dict[str, Any]:
    """The model's structured answer as a dict; DraftError if it is not JSON."""
    try:
        value = json.loads(text)
    except ValueError as exc:
        raise DraftError(["the answer was not the JSON shape asked for"]) from exc
    if not isinstance(value, dict):
        raise DraftError(["the answer was not a JSON object"])
    return value


DECLINED = "declined"  # the model declined the request (FR-010-17)
NO_DRAFT = "no_draft"  # no draft passed the checks after the one retry (FR-010-16)
Create = Callable[[list[dict[str, Any]]], Awaitable[ModelReply]]


async def ask_with_one_retry[T](
    create: Create, messages: list[dict[str, Any]], build: Callable[[dict[str, Any]], T]
) -> T | Literal["declined", "no_draft"]:
    """Ask for a draft; `build` turns the answer into a result or raises DraftError. A draft that
    breaks a rule is asked for once more with the problems (plan A5). Errors `create` raises are
    the caller's: Create with AI, Convert document and the chat draft card each answer them in
    their own way."""
    for attempt in (1, 2):
        reply = await create(messages)
        if reply.stop_reason == "refusal":
            return DECLINED
        try:
            if reply.stop_reason == "max_tokens":
                raise DraftError(["the draft was too long and was cut off; make it shorter"])
            return build(parse(reply.text))
        except DraftError as exc:
            if attempt == 2:
                return NO_DRAFT
            messages = [
                *messages,
                {"role": "assistant", "content": reply.text or "{}"},
                {
                    "role": "user",
                    "content": "That draft cannot be used: "
                    + "; ".join(exc.problems[:20])
                    + ". Send the whole draft again with these fixed.",
                },
            ]
    raise RuntimeError("the draft loop ends in a return")
