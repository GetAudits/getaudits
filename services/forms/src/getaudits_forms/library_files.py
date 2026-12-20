"""The template library (feature 008, plan A1, A3, A10).

Templates are files shipped with the forms service, shared by every tenant and not tenant data:
`library/<industry-id>/<template-id>.json`. They are read once per process and checked at load;
any problem fails the load, so an invalid file stops the service start and fails CI.

Each file holds `id`, `industry`, `name`, `description`, `version`, `standardNamed`, `content`
(the 003 checklist content) and `sampleAnswers` (answers in the 005 shape, used for the sample
report). The checks: the 003 publish rules, at least one scored question, sample answers that fit
their questions and fail 1 to 3 of them, and the wording rules (no compliance claims, no em dash,
no other product's name).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

from getaudits_shared.checklist import (
    AnswerError,
    Content,
    failed_questions,
    validate_answer,
    validate_for_publish,
    walk,
)
from getaudits_shared.field_types import CHOICE_TYPES
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from pydantic.alias_generators import to_camel

LIBRARY_ROOT = Path(__file__).parent / "library"

# Plan A3: the 21 industries, in the order the library lists them.
INDUSTRIES: dict[str, str] = {
    "agriculture": "Agriculture",
    "care-homes": "Care homes",
    "construction": "Construction",
    "home-care": "Home care",
    "entertainment-leisure": "Entertainment and leisure",
    "facilities-services": "Facilities and services",
    "fitness-spa": "Fitness and spa",
    "food-hospitality": "Food and hospitality",
    "health-safety": "Health and safety",
    "healthcare": "Healthcare",
    "hotels-holiday-lets": "Hotels and holiday lets",
    "management-standards": "Management standards",
    "it-data-centres": "IT and data centres",
    "logistics-supply-chain": "Logistics and supply chain",
    "manufacturing": "Manufacturing",
    "workplace-safety-regulations": "Workplace safety regulations",
    "property-inspection": "Property inspection",
    "retail": "Retail",
    "transport-vehicles": "Transport and vehicles",
    "venues-events": "Venues and events",
    "warehouses": "Warehouses",
}
IndustryId = Literal[
    "agriculture",
    "care-homes",
    "construction",
    "home-care",
    "entertainment-leisure",
    "facilities-services",
    "fitness-spa",
    "food-hospitality",
    "health-safety",
    "healthcare",
    "hotels-holiday-lets",
    "management-standards",
    "it-data-centres",
    "logistics-supply-chain",
    "manufacturing",
    "workplace-safety-regulations",
    "property-inspection",
    "retail",
    "transport-vehicles",
    "venues-events",
    "warehouses",
]
assert set(IndustryId.__args__) == set(INDUSTRIES)  # noqa: S101  (kept in step with INDUSTRIES)

# Plan A10 and the constitution: templates never claim compliance or certification.
CLAIM_WORDS = re.compile(
    r"\b(complian(?:t|ce)|certif(?:y|ied|ies|ication|icate)|accredit(?:ed|ation)?|"
    r"guarantee(?:s|d)?)\b",
    re.IGNORECASE,
)
OTHER_PRODUCT = re.compile(r"g[o]audit", re.IGNORECASE)
EM_DASH = "\u2014"
MAX_SAMPLE_FAILS = 3


class TemplateFile(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)]
    industry: IndustryId
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(min_length=1, max_length=1000)]
    version: Annotated[int, Field(ge=1)]
    standard_named: bool = False
    content: Content
    sample_answers: dict[str, Any]


@dataclass(frozen=True)
class Template:
    file: TemplateFile
    question_count: int
    failed_in_sample: int

    @property
    def id(self) -> str:
        return self.file.id


@dataclass(frozen=True)
class LibraryProblem:
    path: str
    code: str
    message: str


class LibraryError(ValueError):
    """The library has invalid files; every problem is listed."""

    def __init__(self, problems: list[LibraryProblem]) -> None:
        self.problems = problems
        lines = "\n".join(f"{p.path}: {p.code}: {p.message}" for p in problems)
        super().__init__(f"template library is invalid:\n{lines}")


@dataclass(frozen=True)
class Library:
    templates: tuple[Template, ...]
    by_industry: dict[str, tuple[Template, ...]] = field(default_factory=dict)

    def get(self, template_id: str) -> Template:
        for t in self.templates:
            if t.id == template_id:
                return t
        raise KeyError(template_id)


def _texts(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)


def _wording(raw: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    words = [
        raw.get("id"),
        raw.get("name"),
        raw.get("description"),
        raw.get("content"),
        raw.get("sampleAnswers"),
    ]
    for text in _texts(words):
        hit = CLAIM_WORDS.search(text)
        if hit:
            out.append(("claim_word", f"no compliance claims: {hit.group(0)!r} in {text!r}"))
        if EM_DASH in text:
            out.append(("em_dash", f"no em dash: {text!r}"))
        if OTHER_PRODUCT.search(text):
            out.append(("other_product", "no other product's name"))
    return out


def _check(
    path: Path, root: Path, raw: dict[str, Any]
) -> tuple[Template | None, list[tuple[str, str]]]:
    problems = _wording(raw)
    try:
        t = TemplateFile.model_validate(raw)
    except ValidationError as e:
        return None, [*problems, ("bad_file", str(e).splitlines()[0] + f" ({e.error_count()})")]
    if path.parent.name != t.industry or path.stem != t.id or path.parent.parent != root:
        problems.append(("misplaced", f"expected {t.industry}/{t.id}.json"))
    problems.extend((p.code, p.message) for p in validate_for_publish(t.content))
    placed = list(walk(t.content))
    scored = t.content.scoring and any(
        q.type in CHOICE_TYPES and any((o.score or 0) > 0 and not o.na for o in q.options)  # type: ignore[union-attr]
        for q in (p.question for p in placed)
    )
    if not scored:
        problems.append(("no_scored_question", "a template needs at least one scored question"))
    questions = {p.question.id: p.question for p in placed}
    for qid, value in t.sample_answers.items():
        if qid not in questions:
            problems.append(
                ("sample_unknown_question", f"sample answer for unknown question {qid}")
            )
            continue
        try:
            validate_answer(questions[qid], value)
        except AnswerError as e:
            problems.append(("sample_bad_answer", f"{qid}: {e.message}"))
    failed = len(failed_questions(t.content, t.sample_answers))
    if not 1 <= failed <= MAX_SAMPLE_FAILS:
        problems.append(("sample_fails", f"the sample answers fail {failed} questions, not 1 to 3"))
    return Template(file=t, question_count=len(placed), failed_in_sample=failed), problems


def load_library(root: Path = LIBRARY_ROOT) -> Library:
    """Read and check every template file under `root`; raise `LibraryError` on any problem."""
    problems: list[LibraryProblem] = []
    templates: list[Template] = []
    seen: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if len(path.relative_to(root).parts) != 2 or path.suffix != ".json":
            problems.append(LibraryProblem(rel, "stray_file", "only <industry>/<id>.json files"))
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            problems.append(LibraryProblem(rel, "not_json", str(e)))
            continue
        if not isinstance(raw, dict):
            problems.append(LibraryProblem(rel, "bad_file", "a template file holds one object"))
            continue
        t, found = _check(path, root, raw)
        problems.extend(LibraryProblem(rel, code, message) for code, message in found)
        if t is None:
            continue
        if t.id in seen:
            problems.append(
                LibraryProblem(rel, "duplicate_template", f"id also used by {seen[t.id]}")
            )
        seen[t.id] = rel
        templates.append(t)
    if problems:
        raise LibraryError(problems)
    order = {industry: i for i, industry in enumerate(INDUSTRIES)}
    templates.sort(key=lambda t: (order[t.file.industry], t.file.name.lower()))
    by_industry = {
        industry: tuple(t for t in templates if t.file.industry == industry)
        for industry in INDUSTRIES
    }
    return Library(templates=tuple(templates), by_industry=by_industry)


@cache
def library(root: Path = LIBRARY_ROOT) -> Library:
    """The library for this process, read once (plan A1)."""
    return load_library(root)
