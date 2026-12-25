"""The template library API (feature 008 T2; plan A2, FR-008-10 to 13, AC-008-03, 04).

Templates are shipped files shared by every tenant (`library_files`), so reads need only forms
view access and touch no tenant data. Using a template makes a tenant checklist: a draft holding
a copy of the template content with new ids everywhere, and the template and version it came
from recorded on the checklist and in the activity log.
"""

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Query, Request
from getaudits_shared.checklist import (
    Content,
    Question,
    failed_questions,
    percentage,
    question_result,
    score,
    visible_questions,
)
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from getaudits_forms.access import CREATE, VIEW, Context
from getaudits_forms.library_files import INDUSTRIES, Library, Template
from getaudits_forms.platform import mark_get_started_done
from getaudits_forms.repo import checklists as repo
from getaudits_forms.routes.checklists import DUPLICATE, _insert
from getaudits_forms.schemas import ChecklistIn, ChecklistOut

router = APIRouter(prefix="/library", tags=["templates"])


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class IndustryOut(_Camel):
    id: str
    label: str
    count: int


class TemplateSection(_Camel):
    id: str
    title: str
    question_count: int


class TemplateCard(_Camel):
    id: str
    industry: str
    industry_label: str
    name: str
    description: str
    version: int
    standard_named: bool
    question_count: int
    section_count: int
    # Not required in the contract: a page loaded before this field was added keeps working.
    sections: list[TemplateSection] = Field(default_factory=list)


class TemplateOut(TemplateCard):
    content: dict[str, Any]
    sample_answers: dict[str, Any]


class TemplateQuery(PageParams):
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    industry: str | None = None


class SectionScore(_Camel):
    id: str
    title: str
    score: float
    max_score: float
    percentage: float | None


class FailedAnswer(_Camel):
    question_id: str
    section_title: str
    question_text: str
    answer: str


class SampleReportOut(_Camel):
    score: float
    max_score: float
    percentage: float | None
    sections: list[SectionScore]
    failed: list[FailedAnswer]


def _library(request: Request) -> Library:
    """The library `create_app` read and checked (008 A1), not a second copy."""
    return request.app.state.library


def _card(t: Template) -> TemplateCard:
    f = t.file
    sections = [
        TemplateSection(
            id=s.id,
            title=s.title,
            question_count=len(s.questions) + sum(len(sub.questions) for sub in s.subsections),
        )
        for page in f.content.pages
        for s in page.sections
    ]
    return TemplateCard(
        id=f.id,
        industry=f.industry,
        industry_label=INDUSTRIES[f.industry],
        name=f.name,
        description=f.description,
        version=f.version,
        standard_named=f.standard_named,
        question_count=t.question_count,
        section_count=len(sections),
        sections=sections,
    )


def _template(request: Request, template_id: str) -> Template:
    try:
        return _library(request).get(template_id)
    except KeyError:
        raise ApiError(404, "not_found", "Template not found") from None


def remap_ids(content: Content) -> Content:
    """A copy with a new id for every page, section, subsection, question and option, and each
    condition pointed at the copied question and options (plan A2)."""
    data = content.model_dump(mode="json", by_alias=True)
    fresh: dict[str, str] = {}

    def renew(node: dict[str, Any]) -> None:
        fresh[node["id"]] = node["id"] = new_id()

    for page in data["pages"]:
        renew(page)
        for section in page["sections"]:
            groups = [section, *section.get("subsections", [])]
            for group in groups:
                if group is not section:
                    renew(group)
                for q in group.get("questions", []):
                    renew(q)
                    for option in q.get("options", []):
                        renew(option)
            renew(section)
    for page in data["pages"]:
        for section in page["sections"]:
            for group in [section, *section.get("subsections", [])]:
                for q in group.get("questions", []):
                    cond = q.get("condition")
                    if not cond:
                        continue
                    cond["questionId"] = fresh[cond["questionId"]]
                    if cond.get("anyOf") is not None:
                        cond["anyOf"] = [fresh[i] for i in cond["anyOf"]]
    return Content.model_validate(data)


def _answer_text(q: Question, value: object) -> str:
    options = {o.id: o.label for o in getattr(q, "options", [])}
    if isinstance(value, list):
        return ", ".join(options.get(v, "") for v in value)
    return "" if value is None else str(value)


@router.get("/industries", response_model=list[IndustryOut], response_model_by_alias=True)
async def list_industries(ctx: Context, request: Request) -> list[IndustryOut]:
    """The 21 industries in library order, each with its number of templates (FR-008-09)."""
    ctx.require(VIEW)
    lib = _library(request)
    return [
        IndustryOut(id=i, label=label, count=len(lib.by_industry[i]))
        for i, label in INDUSTRIES.items()
    ]


@router.get("/templates", response_model=Page[TemplateCard], response_model_by_alias=True)
async def list_templates(
    ctx: Context, request: Request, q: Annotated[TemplateQuery, Query()]
) -> Page[TemplateCard]:
    """Templates by industry and search over name, description and industry, paged (FR-008-10)."""
    ctx.require(VIEW)
    needle = q.search.lower()
    cards = [
        _card(t)
        for t in _library(request).templates
        if (q.industry is None or t.file.industry == q.industry)
        and (
            not needle
            or needle in t.file.name.lower()
            or needle in t.file.description.lower()
            or needle in INDUSTRIES[t.file.industry].lower()
        )
    ]
    start = (q.page - 1) * q.size
    return Page.build(cards[start : start + q.size], len(cards), q)


@router.get("/templates/{template_id}", response_model=TemplateOut, response_model_by_alias=True)
async def get_template(ctx: Context, request: Request, template_id: str) -> TemplateOut:
    """The template's content for the read-only preview, and its sample answers (FR-008-11)."""
    ctx.require(VIEW)
    t = _template(request, template_id)
    return TemplateOut(
        **_card(t).model_dump(),
        content=t.file.content.model_dump(mode="json", by_alias=True),
        sample_answers=t.file.sample_answers,
    )


@router.get(
    "/templates/{template_id}/sample-report",
    response_model=SampleReportOut,
    response_model_by_alias=True,
)
async def sample_report(ctx: Context, request: Request, template_id: str) -> SampleReportOut:
    """The template answered with its sample answers, scored with the 003 and 005 rules: the
    score, the score by section and the failed answers (FR-008-11, AC-008-03)."""
    ctx.require(VIEW)
    t = _template(request, template_id)
    content, answers = t.file.content, t.file.sample_answers
    shown = {q.id for q in visible_questions(content, answers)}
    sections: list[SectionScore] = []
    where: dict[str, str] = {}
    for page in content.pages:
        for section in page.sections:
            total = maximum = 0.0
            for group in [section, *section.subsections]:
                for q in group.questions:
                    where[q.id] = section.title
                    if q.id not in shown:
                        continue
                    result = question_result(q, answers.get(q.id), scoring=content.scoring)
                    total += result.score or 0.0
                    maximum += result.max_score or 0.0
            sections.append(
                SectionScore(
                    id=section.id,
                    title=section.title,
                    score=total,
                    max_score=maximum,
                    percentage=percentage(total, maximum),
                )
            )
    total, maximum = score(content, answers)
    questions = {q.id: q for q in visible_questions(content, answers)}
    failed = [
        FailedAnswer(
            question_id=qid,
            section_title=where[qid],
            question_text=questions[qid].text,
            answer=_answer_text(questions[qid], answers.get(qid)),
        )
        for qid in failed_questions(content, answers)
    ]
    return SampleReportOut(
        score=total,
        max_score=maximum,
        percentage=percentage(total, maximum),
        sections=sections,
        failed=failed,
    )


@router.post(
    "/templates/{template_id}/use",
    status_code=201,
    response_model=ChecklistOut,
    response_model_by_alias=True,
)
async def use_template(
    ctx: Context,
    request: Request,
    template_id: str,
    body: ChecklistIn,
    background: BackgroundTasks,
) -> ChecklistOut:
    """A new draft checklist holding a copy of the template with new ids, recording the template
    and version it came from (FR-008-12, 13, AC-008-04). The library file is never changed."""
    ctx.require_unscoped(CREATE)
    t = _template(request, template_id)
    if await repo.name_taken(ctx.cur, body.name):
        raise ApiError(409, "duplicate_name", DUPLICATE)
    details = body.model_dump()
    if not details["description"]:
        details["description"] = t.file.description
    source = {"source_template_id": t.file.id, "source_template_version": t.file.version}
    made = await _insert(
        ctx, {**details, **source}, remap_ids(t.file.content), "create_from_template"
    )
    # 008 T4 (plan A7): using a template marks get started done, after the commit.
    background.add_task(mark_get_started_done, request, ctx.tenant_id, ctx.user_id)
    return made
