"""Checklist content: one JSON document per version (003 plan A7; BR-003-02 to 06).

Moved from the forms service to the shared package in 005 T1 (005 plan A5), so the audits
service checks and scores answers with the same code that forms publishes with.

`Content` is checked on every save: types, settings and the limits in BR-003-05. Rules that a
draft may break while being built (empty text, too few options, missing scores, conditions) are
checked only at publish, by `validate_for_publish`, which returns every problem with where it is.
Ids are 32-character lowercase hex, made once by the builder and kept across versions (BR-003-06).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

from getaudits_shared.field_types import CHOICE_TYPES, COLOURS, NUMERIC_TYPES

Id = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
ShortText = Annotated[str, StringConstraints(max_length=200)]
HelpText = Annotated[str, StringConstraints(max_length=1000)]
Colour = Literal["green", "red", "amber", "blue", "purple", "grey"]
assert set(COLOURS) == set(Colour.__args__)  # noqa: S101  (kept in step with field_types)

MAX_PAGES = 50
MAX_SECTIONS = 100
MAX_QUESTIONS = 1000
MAX_OPTIONS = 100


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class Link(_Model):
    label: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    url: Annotated[str, StringConstraints(pattern=r"^https://[^\s]+$", max_length=2000)]


class Compare(_Model):
    op: Literal["eq", "gt", "lt"]
    value: float


class Condition(_Model):
    question_id: Id
    any_of: Annotated[list[Id], Field(max_length=MAX_OPTIONS)] | None = None
    compare: Compare | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> Condition:
        if (self.any_of is None) == (self.compare is None):
            raise ValueError("a condition needs either anyOf or compare")
        return self


class Option(_Model):
    id: Id
    label: ShortText = ""
    colour: Colour = "grey"
    score: Annotated[float, Field(ge=0, le=100)] | None = None
    failed: bool = False
    require_photo: bool = False
    require_comment: bool = False
    na: bool = False


class Picture(_Model):
    """A reference picture shown with the question (019 FR-019-05, plan A3)."""

    key: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    content_type: Literal["image/png", "image/jpeg", "image/webp"]


class NotifyOnFail(_Model):
    """Who is emailed when the question is answered with a failed answer (019 FR-019-06)."""

    user_ids: Annotated[list[Id], Field(max_length=10)] = Field(default_factory=list)
    role_ids: Annotated[list[Id], Field(max_length=5)] = Field(default_factory=list)


class _Question(_Model):
    id: Id
    text: Annotated[str, StringConstraints(max_length=2000)] = ""
    help: HelpText = ""
    required: bool = False
    default_comments: Annotated[
        list[Annotated[str, StringConstraints(max_length=500)]], Field(max_length=20)
    ] = Field(default_factory=list)
    links: Annotated[list[Link], Field(max_length=5)] = Field(default_factory=list)
    condition: Condition | None = None
    # 019 plan A1: defaults keep content saved before 019 as it was (AC-019-08).
    enabled: bool = True
    picture: Picture | None = None
    tag_ids: Annotated[list[Id], Field(max_length=10)] = Field(default_factory=list)


class DateTimeQuestion(_Question):
    type: Literal["datetime"]
    mode: Literal["date", "datetime", "time"] = "datetime"


class TextQuestion(_Question):
    type: Literal["text"]
    format: Literal["short", "long"] = "short"
    default_text: Annotated[str, StringConstraints(max_length=2000)] = ""
    max_length: Annotated[int, Field(ge=1, le=10000)] = 2000


class NumberQuestion(_Question):
    type: Literal["number"]
    format: Literal["integer", "decimal", "currency", "percentage"] = "decimal"
    unit: Annotated[str, StringConstraints(max_length=20)] = ""
    default: float | None = None
    min: float | None = None
    max: float | None = None


class EmailQuestion(_Question):
    type: Literal["email"]
    placeholder: ShortText = ""


class PhoneQuestion(_Question):
    type: Literal["phone"]
    placeholder: ShortText = ""
    country_code: Annotated[str, StringConstraints(pattern=r"^\+[0-9]{1,4}$")] | None = None


class RatingQuestion(_Question):
    type: Literal["rating"]
    style: Literal["stars", "faces", "thumbs", "numeric", "hearts"] = "stars"
    scale: Literal[3, 5, 10] = 5
    labels: Annotated[list[ShortText], Field(max_length=10)] = Field(default_factory=list)


class SliderQuestion(_Question):
    type: Literal["slider"]
    min: float = 0
    max: float = 100
    step: float = 1
    unit: Annotated[str, StringConstraints(max_length=20)] = ""
    default: float | None = None


class _ChoiceQuestion(_Question):
    options: Annotated[list[Option], Field(max_length=MAX_OPTIONS)] = Field(default_factory=list)
    notify_on_fail: NotifyOnFail = Field(default_factory=NotifyOnFail)
    action_required: bool = False


IncidentRole = Literal["category", "severity", "classification"]


class DropdownQuestion(_ChoiceQuestion):
    type: Literal["dropdown"]
    # 007 FR-007-34: what this answer means on an incident form (plan A10).
    incident_role: IncidentRole | None = None


class SingleChoiceQuestion(_ChoiceQuestion):
    type: Literal["single-choice"]
    display: Literal["button", "radio"] = "button"
    incident_role: IncidentRole | None = None


class MultipleChoiceQuestion(_ChoiceQuestion):
    type: Literal["multiple-choice"]
    min_selections: Annotated[int, Field(ge=0, le=MAX_OPTIONS)] = 0
    max_selections: Annotated[int, Field(ge=1, le=MAX_OPTIONS)] | None = None


Question = Annotated[
    DateTimeQuestion
    | TextQuestion
    | NumberQuestion
    | EmailQuestion
    | PhoneQuestion
    | RatingQuestion
    | SliderQuestion
    | DropdownQuestion
    | SingleChoiceQuestion
    | MultipleChoiceQuestion,
    Field(discriminator="type"),
]
ChoiceQuestion = DropdownQuestion | SingleChoiceQuestion | MultipleChoiceQuestion


class Subsection(_Model):
    id: Id
    title: ShortText = ""
    help: HelpText = ""
    questions: Annotated[list[Question], Field(max_length=MAX_QUESTIONS)] = Field(
        default_factory=list
    )


class Section(Subsection):
    subsections: Annotated[list[Subsection], Field(max_length=MAX_SECTIONS)] = Field(
        default_factory=list
    )


class Page(_Model):
    id: Id
    title: ShortText = ""
    sections: Annotated[list[Section], Field(max_length=MAX_SECTIONS)] = Field(default_factory=list)


class Content(_Model):
    scoring: bool = True
    # 007 FR-007-34: an incident checklist records incidents through the audit flow.
    kind: Literal["audit", "incident"] = "audit"
    # 009 FR-009-26 (plan A13): whether starting an audit asks who was seen; content saved before
    # it reads as off.
    person_seen: Literal["off", "optional", "required"] = "off"
    pages: Annotated[list[Page], Field(max_length=MAX_PAGES)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _question_limit(self) -> Content:
        if sum(1 for _ in walk(self)) > MAX_QUESTIONS:
            raise ValueError(f"a checklist holds at most {MAX_QUESTIONS} questions")
        return self

    @model_validator(mode="after")
    def _incident_roles(self) -> Content:
        roles = [r for r in (incident_role(p.question) for p in walk(self)) if r is not None]
        if roles and self.kind != "incident":
            raise ValueError("only an incident checklist can carry incident roles")
        repeated = sorted({r for r in roles if roles.count(r) > 1})
        if repeated:
            raise ValueError(f"incident role {repeated[0]} is used by more than one question")
        return self


@dataclass(frozen=True)
class Problem:
    code: str
    message: str
    page_id: str | None = None
    section_id: str | None = None
    question_id: str | None = None


@dataclass(frozen=True)
class Placed:
    page: Page
    section: Subsection
    question: Question


def walk(content: Content) -> Iterator[Placed]:
    """Questions in reading order: page, section, its questions, then its subsections."""
    for page in content.pages:
        for section in page.sections:
            for question in section.questions:
                yield Placed(page, section, question)
            for sub in section.subsections:
                for question in sub.questions:
                    yield Placed(page, sub, question)


def question_order(content: Content) -> list[str]:
    return [p.question.id for p in walk(content)]


def counts(content: Content) -> tuple[int, int]:
    """(questions, sections including subsections)."""
    sections = sum(len(s.subsections) + 1 for p in content.pages for s in p.sections)
    return sum(1 for _ in walk(content)), sections


def _problem(code: str, message: str, at: Placed | None = None) -> Problem:
    if at is None:
        return Problem(code, message)
    return Problem(code, message, at.page.id, at.section.id, at.question.id)


def _all_ids(content: Content) -> Iterator[str]:
    for page in content.pages:
        yield page.id
        for section in page.sections:
            yield section.id
            for sub in section.subsections:
                yield sub.id
        for placed in walk(Content.model_construct(pages=[page])):  # already validated
            yield placed.question.id
            for opt in getattr(placed.question, "options", ()):
                yield opt.id


def _range_ok(q: Question) -> bool:
    if isinstance(q, NumberQuestion):
        if q.min is not None and q.max is not None and q.min >= q.max:
            return False
        low = q.min if q.min is not None else float("-inf")
        high = q.max if q.max is not None else float("inf")
        return q.default is None or low <= q.default <= high
    if isinstance(q, SliderQuestion):
        if q.min >= q.max or q.step <= 0 or q.step > q.max - q.min:
            return False
        return q.default is None or q.min <= q.default <= q.max
    if isinstance(q, RatingQuestion):
        return len(q.labels) <= q.scale
    return True


def _choice_problems(q: ChoiceQuestion, scoring: bool, at: Placed) -> list[Problem]:
    out = []
    real = [o for o in q.options if not o.na]
    if len(real) < 2:
        out.append(_problem("too_few_options", "Give at least two answers that are not N/A", at))
    labels = [o.label.strip().lower() for o in q.options]
    if any(not label for label in labels):
        out.append(_problem("empty_option", "Every answer needs a label", at))
    elif len(set(labels)) != len(labels):
        out.append(_problem("duplicate_option_label", "Answer labels must differ", at))
    if scoring and any(o.score is None for o in real):
        out.append(_problem("missing_score", "Give every answer a score", at))
    if isinstance(q, MultipleChoiceQuestion):
        top = q.max_selections if q.max_selections is not None else len(real)
        if q.min_selections > top or top > len(real):
            out.append(_problem("bad_selection_range", "Selection limits do not fit", at))
    return out


def _condition_problems(content: Content) -> list[Problem]:
    out = []
    seen: dict[str, Question] = {}
    every = {p.question.id: p.question for p in walk(content)}
    for placed in walk(content):
        cond = placed.question.condition
        if cond is not None:
            target = seen.get(cond.question_id)
            if target is None:
                code = (
                    "condition_not_earlier"
                    if cond.question_id in every
                    else "condition_unknown_question"
                )
                out.append(_problem(code, "Show only after an earlier question", placed))
            elif cond.any_of is not None:
                if target.type not in CHOICE_TYPES:
                    out.append(_problem("condition_bad_type", "Pick a choice question", placed))
                else:
                    known = {o.id for o in target.options}
                    if not cond.any_of or not set(cond.any_of) <= known:
                        out.append(_problem("condition_unknown_answer", "Pick its answers", placed))
            elif target.type not in NUMERIC_TYPES:
                out.append(_problem("condition_bad_type", "Compare only numbers", placed))
        seen[placed.question.id] = placed.question
    return out


def move_problems(content: Content) -> list[Problem]:
    """Conditions a move would break (BR-003-03, AC-003-05)."""
    return [p for p in _condition_problems(content) if p.code == "condition_not_earlier"]


def without_disabled(content: Content) -> Content:
    """The version that is published: the draft minus disabled questions (019 plan A2).
    Pages, sections and subsections stay, even when every question in them is off."""

    def keep(container: Subsection) -> dict:
        return {"questions": [q for q in container.questions if q.enabled]}

    pages = [
        page.model_copy(
            update={
                "sections": [
                    section.model_copy(
                        update={
                            **keep(section),
                            "subsections": [
                                sub.model_copy(update=keep(sub)) for sub in section.subsections
                            ],
                        }
                    )
                    for section in page.sections
                ]
            }
        )
        for page in content.pages
    ]
    return content.model_copy(update={"pages": pages})


def _quoted(q: Question) -> str:
    return f'"{q.text.strip() or "Untitled question"}"'


def _disabled_condition_problems(content: Content) -> list[Problem]:
    """An enabled question may not depend on a disabled one (FR-019-02, AC-019-02)."""
    off = {p.question.id: p.question for p in walk(content) if not p.question.enabled}
    out = []
    for placed in walk(content):
        cond = placed.question.condition
        if placed.question.enabled and cond is not None and cond.question_id in off:
            message = (
                f"{_quoted(placed.question)} shows only after {_quoted(off[cond.question_id])},"
                " which is turned off"
            )
            out.append(_problem("condition_on_disabled", message, placed))
    return out


def validate_for_publish(content: Content) -> list[Problem]:
    out: list[Problem] = []
    ids = list(_all_ids(content))
    if len(set(ids)) != len(ids):
        out.append(_problem("duplicate_id", "Two items share an id"))
    on_disabled = _disabled_condition_problems(content)
    out.extend(on_disabled)
    named = {p.question_id for p in on_disabled}
    content = without_disabled(content)  # what is published is what is checked
    placed = list(walk(content))
    if not placed:
        out.append(_problem("no_questions", "Add at least one question"))
    for at in placed:
        q = at.question
        if not q.text.strip():
            out.append(_problem("empty_text", "Every question needs text", at))
        if q.type in CHOICE_TYPES:
            out.extend(_choice_problems(q, content.scoring, at))  # type: ignore[arg-type]
        if not _range_ok(q):
            out.append(_problem("bad_range", "Check the minimum, maximum, step and default", at))
    out.extend(p for p in _condition_problems(content) if p.question_id not in named)
    if content.kind == "incident" and not any(
        incident_role(p.question) == "category" for p in placed
    ):
        out.append(
            _problem(
                "incident_category_missing",
                "An incident form needs a single choice or dropdown question for the category",
            )
        )
    return out


def incident_role(q: Question) -> str | None:
    """The question's incident role, or None (only single choice and dropdown carry one)."""
    return getattr(q, "incident_role", None)


def _question_max(q: Question) -> float:
    if q.type not in CHOICE_TYPES:
        return 0.0
    scores = sorted(
        (o.score for o in q.options if not o.na and o.score is not None),  # type: ignore[union-attr]
        reverse=True,
    )
    if not scores:
        return 0.0
    if isinstance(q, MultipleChoiceQuestion):
        top = q.max_selections if q.max_selections is not None else len(scores)
        return float(sum(scores[:top]))
    return float(scores[0])


@dataclass(frozen=True)
class QuestionResult:
    """One answered question as the score counts it (007 analytics answer facts)."""

    score: float | None
    max_score: float | None
    failed: bool
    not_applicable: bool


def question_result(q: Question, chosen: object, *, scoring: bool = True) -> QuestionResult:
    """Score, maximum, failed and N/A of one visible question, as `score` and
    `failed_questions` count it: N/A counts for neither; questions without options score None."""
    if q.type not in CHOICE_TYPES:
        return QuestionResult(None, None, False, False)
    picked = [o for o in q.options if isinstance(chosen, Sequence) and o.id in chosen]  # type: ignore[union-attr]
    na = any(o.na for o in picked)
    failed = any(o.failed for o in picked)
    if not scoring or na:
        return QuestionResult(None, None, failed, na)
    return QuestionResult(float(sum(o.score or 0 for o in picked)), _question_max(q), failed, na)


def max_score(content: Content) -> float:
    """The version's maximum, with every question shown and none answered N/A."""
    if not content.scoring:
        return 0.0
    return sum(_question_max(p.question) for p in walk(content))


Answers = Mapping[str, Sequence[str] | float | None]


def _visible(q: Question, answers: Answers, shown: dict[str, Question]) -> bool:
    cond = q.condition
    if cond is None:
        return True
    target = shown.get(cond.question_id)
    if target is None:
        return False
    answer = answers.get(cond.question_id)
    if cond.any_of is not None:
        return isinstance(answer, Sequence) and bool(set(answer) & set(cond.any_of))
    if not isinstance(answer, int | float) or cond.compare is None:
        return False
    value, limit = float(answer), cond.compare.value
    return {"eq": value == limit, "gt": value > limit, "lt": value < limit}[cond.compare.op]


def visible(content: Content, answers: Answers) -> list[Placed]:
    """The questions shown for these answers, in reading order (hidden ones are left out, as
    `score` leaves them out)."""
    out: list[Placed] = []
    shown: dict[str, Question] = {}
    for placed in walk(content):
        if _visible(placed.question, answers, shown):
            shown[placed.question.id] = placed.question
            out.append(placed)
    return out


def score(content: Content, answers: Answers) -> tuple[float, float]:
    """(score, maximum) for one set of answers (BR-003-04).

    Choice answers are lists of option ids; numeric answers are numbers. Hidden questions and
    questions answered N/A count for neither; unanswered visible questions count in the maximum.
    """
    if not content.scoring:
        return 0.0, 0.0
    total = maximum = 0.0
    shown: dict[str, Question] = {}
    for placed in walk(content):
        q = placed.question
        if not _visible(q, answers, shown):
            continue
        shown[q.id] = q
        if q.type not in CHOICE_TYPES:
            continue
        chosen = answers.get(q.id)
        picked = [o for o in q.options if isinstance(chosen, Sequence) and o.id in chosen]  # type: ignore[union-attr]
        if any(o.na for o in picked):
            continue
        maximum += _question_max(q)
        total += sum(o.score or 0 for o in picked)
    return total, maximum


@dataclass(frozen=True)
class SectionScore:
    """One top-level section's actual and target (006 FR-006-25); subsections count in it."""

    section_id: str
    title: str
    score: float
    max_score: float


def section_scores(content: Content, answers: Answers) -> list[SectionScore]:
    """`score` split by top-level section, in reading order; empty when scoring is off."""
    if not content.scoring:
        return []
    out: list[SectionScore] = []
    shown: dict[str, Question] = {}
    for page in content.pages:
        for section in page.sections:
            total = maximum = 0.0
            questions = [
                *section.questions,
                *(q for sub in section.subsections for q in sub.questions),
            ]
            for q in questions:
                if not _visible(q, answers, shown):
                    continue
                shown[q.id] = q
                if q.type not in CHOICE_TYPES:
                    continue
                chosen = answers.get(q.id)
                picked = [o for o in q.options if isinstance(chosen, Sequence) and o.id in chosen]  # type: ignore[union-attr]
                if any(o.na for o in picked):
                    continue
                maximum += _question_max(q)
                total += sum(o.score or 0 for o in picked)
            out.append(SectionScore(section.id, section.title, total, maximum))
    return out


def percentage(total: float, maximum: float) -> float | None:
    """One decimal, half up (BR-003-04), as `Math.round(total * 1000 / max) / 10` is in
    `@getaudits/checklist`, so the browser and the services agree on every value."""
    return math.floor(total * 1000 / maximum + 0.5) / 10 if maximum > 0 else None


def visible_questions(content: Content, answers: Answers) -> list[Question]:
    """Questions shown for these answers, in reading order (conditions, FR-005-10)."""
    shown: dict[str, Question] = {}
    for placed in walk(content):
        if _visible(placed.question, answers, shown):
            shown[placed.question.id] = placed.question
    return list(shown.values())


def failed_questions(content: Content, answers: Answers) -> list[str]:
    """Ids of visible choice questions answered with an option marked failed."""
    out: list[str] = []
    for q in visible_questions(content, answers):
        chosen = answers.get(q.id)
        if not (q.type in CHOICE_TYPES and isinstance(chosen, list)):
            continue
        if any(o.failed and o.id in chosen for o in q.options):  # type: ignore[union-attr]
            out.append(q.id)
    return out


def marks(content: Content, answers: Answers) -> str:
    """One letter per visible question in reading order, `.` between sections (023 FR-023-05).

    `f` failed, `n` not applicable, `p` passed or answered, `o` not answered yet.
    """
    shown = {q.id for q in visible_questions(content, answers)}
    failed = set(failed_questions(content, answers))
    sections: dict[str, str] = {}
    for placed in walk(content):
        q = placed.question
        if q.id not in shown:
            continue
        chosen = answers.get(q.id)
        if q.id in failed:
            letter = "f"
        elif chosen is None or chosen in ("", []):
            letter = "o"
        elif q.type in CHOICE_TYPES and any(o.na and o.id in chosen for o in q.options):  # type: ignore[union-attr]
            letter = "n"
        else:
            letter = "p"
        sections[placed.section.id] = sections.get(placed.section.id, "") + letter
    return ".".join(sections.values())


class AnswerError(ValueError):
    """An answer that does not fit its question (BR-005-05)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s.]{2,}$")
_PHONE = re.compile(r"^\+?[0-9][0-9 ()\-]{4,23}[0-9]$")
_DATE_FORMATS = {"date": "%Y-%m-%d", "time": "%H:%M", "datetime": "%Y-%m-%dT%H:%M"}


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise AnswerError("wrong_type", "this question takes a number")
    if not math.isfinite(value):
        raise AnswerError("wrong_type", "this question takes a number")
    return float(value)


def _in_range(value: float, low: float | None, high: float | None) -> None:
    if (low is not None and value < low) or (high is not None and value > high):
        raise AnswerError("out_of_range", f"the answer must be between {low} and {high}")


def _check_choice(q: ChoiceQuestion, value: object) -> None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise AnswerError("wrong_type", "this question takes a list of options")
    ids = {o.id for o in q.options}
    if any(v not in ids for v in value):
        raise AnswerError("unknown_option", "an option is not part of this question")
    if len(set(value)) != len(value):
        raise AnswerError("duplicate_option", "an option is chosen twice")
    if isinstance(q, MultipleChoiceQuestion):
        top = q.max_selections if q.max_selections is not None else len(q.options)
    else:
        top = 1
    if len(value) > top:
        raise AnswerError("too_many", f"choose at most {top}")


def _check_text(q: Question, value: object) -> str:
    if not isinstance(value, str):
        raise AnswerError("wrong_type", "this question takes text")
    limit = q.max_length if isinstance(q, TextQuestion) else 320
    if len(value) > limit:
        raise AnswerError("too_long", f"the answer can be at most {limit} characters")
    return value


def validate_answer(q: Question, value: object) -> None:
    """Refuse an answer that does not fit its question (BR-005-05); None clears an answer."""
    if value is None:
        return
    if isinstance(q, DropdownQuestion | SingleChoiceQuestion | MultipleChoiceQuestion):
        _check_choice(q, value)
    elif isinstance(q, NumberQuestion):
        number = _number(value)
        if q.format == "integer" and not number.is_integer():
            raise AnswerError("not_integer", "the answer must be a whole number")
        _in_range(number, q.min, q.max)
    elif isinstance(q, RatingQuestion):
        number = _number(value)
        if not number.is_integer():
            raise AnswerError("not_integer", "the rating must be a whole number")
        _in_range(number, 1, q.scale)
    elif isinstance(q, SliderQuestion):
        number = _number(value)
        _in_range(number, q.min, q.max)
        steps = (number - q.min) / q.step
        if abs(steps - round(steps)) > 1e-9:
            raise AnswerError("off_step", f"the answer must move in steps of {q.step}")
    elif isinstance(q, TextQuestion):
        _check_text(q, value)
    elif isinstance(q, EmailQuestion):
        if not _EMAIL.match(_check_text(q, value)):
            raise AnswerError("invalid_email", "enter an email address")
    elif isinstance(q, PhoneQuestion):
        if not _PHONE.match(_check_text(q, value)):
            raise AnswerError("invalid_phone", "enter a phone number")
    elif isinstance(q, DateTimeQuestion):
        text = _check_text(q, value)
        try:
            datetime.strptime(text, _DATE_FORMATS[q.mode])
        except ValueError as exc:
            raise AnswerError("invalid_date", "enter a valid date or time") from exc


def starter() -> Content:
    """A new checklist's first draft: one page with one empty section (plan, POST /checklists)."""
    from getaudits_shared.ids import new_id

    return Content(
        pages=[
            Page(id=new_id(), title="Page 1", sections=[Section(id=new_id(), title="Section 1")])
        ]
    )
