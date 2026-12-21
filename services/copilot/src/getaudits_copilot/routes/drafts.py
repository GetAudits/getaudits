"""Create with AI (feature 010 T4; FR-010-05, 06, 16, 17; AC-010-02, 06; plan A4, A5).

`POST /drafts` asks the model for a checklist draft as structured output, turns it into
checklist content and checks it (`drafts.to_content`). A draft that breaks a rule is asked for
again once, with the problems; a second failure is refused with FR-010-16's text. A request the
model declines answers FR-010-17's text. Nothing is saved here: the author saves the draft through
forms (T5), which labels it an AI draft.

Every call's tokens are counted, also when the draft is refused, so refusals are returned as
responses (the request's transaction commits) rather than raised (which would roll it back).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from getaudits_shared.checklist import Content, counts
from getaudits_shared.errors import ApiError
from getaudits_shared.industries import INDUSTRIES, IndustryId
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from getaudits_copilot import drafts, prompts
from getaudits_copilot.access import CHECKLISTS, CREATE_CHECKLIST, Context, CopilotContext
from getaudits_copilot.guard import after_model, before_model, refuse
from getaudits_copilot.model import ModelReply, ModelRequest, ModelUnavailableError

router = APIRouter(tags=["ai drafts"])

LABEL = "AI draft. Check it before you rely on it."
REFUSED = "Copilot could not help with that request."
NO_DRAFT = "Could not create a draft. Try rewording your request."
UNAVAILABLE = "The AI service cannot be reached. Try again later."
MAX_TOKENS = 16_000


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class DraftIn(Camel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10)] = Field(
        max_length=2000
    )
    industry: IndustryId | None = None
    scoring: Literal["pass_fail", "graded", "none"] = "pass_fail"
    questions: Annotated[int, Field(ge=10, le=60)] = 20


class DraftOut(Camel):
    name: str
    description: str
    content: Content
    question_count: int
    section_count: int
    # FR-010-16: shown with every AI result.
    label: str = LABEL


def _ask(body: DraftIn) -> str:
    lines = [f"Draft a checklist for this: {body.description}"]
    if body.industry:
        lines.append(f"Industry: {INDUSTRIES[body.industry]}.")
    lines.append(prompts.SCORING[body.scoring])
    lines.append(f"About {body.questions} questions.")
    return "\n".join(lines)


async def _call(
    ctx: CopilotContext, request: Request, system: str, messages: list[dict], schema: dict
) -> ModelReply:
    try:
        reply = await request.app.state.model.create(
            ModelRequest(
                system=system,
                messages=messages,
                max_tokens=MAX_TOKENS,
                effort="medium",
                schema=schema,
            )
        )
    except ModelUnavailableError as exc:
        raise ApiError(503, "ai_unavailable", UNAVAILABLE) from exc
    await after_model(ctx, request, reply)
    return reply


async def draft_with_one_retry[T](
    ctx: CopilotContext,
    request: Request,
    *,
    system: str,
    messages: list[dict],
    schema: dict,
    build: Callable[[dict[str, Any]], T],
) -> T | JSONResponse:
    """Ask for a draft; `build` turns the answer into a result or raises DraftError. One retry
    with the problems (plan A5), then FR-010-16's refusal; a declined request gets FR-010-17's.
    Shared by Create with AI and Convert document (T6)."""
    for attempt in (1, 2):
        try:
            reply = await _call(ctx, request, system, messages, schema)
        except ApiError:
            if attempt == 1:
                raise
            # The first call's tokens are counted: answer without rolling them back (CodeAnt
            # on #429).
            return refuse(request, 503, "ai_unavailable", UNAVAILABLE)
        if reply.stop_reason == "refusal":
            return refuse(request, 422, "ai_refused", REFUSED)
        try:
            if reply.stop_reason == "max_tokens":
                raise drafts.DraftError(["the draft was too long and was cut off; make it shorter"])
            return build(drafts.parse(reply.text))
        except drafts.DraftError as exc:
            if attempt == 2:
                return refuse(request, 422, "ai_draft_refused", NO_DRAFT)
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


def draft_out(draft: drafts.Draft) -> dict[str, Any]:
    questions, sections = counts(draft.content)
    return {
        "name": draft.name,
        "description": draft.description,
        "content": draft.content,
        "question_count": questions,
        "section_count": sections,
    }


@router.post(
    "/drafts",
    response_model=DraftOut,
    response_model_by_alias=True,
    summary="Draft a checklist with AI (nothing is saved)",
    responses={422: {"description": "The model declined, or no draft passed the checks"}},
)
async def create_draft(body: DraftIn, ctx: Context, request: Request) -> DraftOut | JSONResponse:
    ctx.require(CHECKLISTS, CREATE_CHECKLIST)
    await before_model(ctx, request)
    return await draft_with_one_retry(
        ctx,
        request,
        system=prompts.DRAFT_SYSTEM,
        messages=[{"role": "user", "content": _ask(body)}],
        schema=drafts.DRAFT_SCHEMA,
        build=lambda raw: DraftOut(**draft_out(drafts.to_content(raw))),
    )
