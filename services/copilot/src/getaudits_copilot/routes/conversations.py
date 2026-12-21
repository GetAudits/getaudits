"""Copilot conversations (feature 010 T8; FR-010-11, 12, 13; plan A15).

A person sees only their own conversations, newest first, each named by its first question, and
opens one to read it again: questions and answers in order, each answer with its figures and any
checklist draft cards. Deleting a conversation removes it at once with its messages
(FR-010-12); the daily sweep (`sweep.py`) removes those untouched for 90 days. Neither needs AI
to be on: a person can always read and delete what they asked.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Response
from getaudits_shared.checklist import Content
from getaudits_shared.errors import ApiError
from pydantic import StringConstraints

from getaudits_copilot.access import COPILOT, USE, Context, CopilotContext
from getaudits_copilot.routes.drafts import LABEL, Camel

router = APIRouter(tags=["copilot"])

_ID = r"^[0-9a-f]{32}$"
ConversationId = Annotated[str, StringConstraints(pattern=_ID)]
NO_FIGURES = "This answer used no figures."
MAX_MESSAGES = 1000


class ConversationOut(Camel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationsOut(Camel):
    items: list[ConversationOut]
    total: int


class Figure(Camel):
    tool: str
    label: str
    link: str


class ChatDraft(Camel):
    """A checklist draft offered in an answer (FR-010-13): Open as draft shows it in the preview
    with Use this draft (FR-010-06), which saves it through forms as an AI draft (FR-010-07)."""

    name: str
    description: str
    content: Content
    question_count: int
    section_count: int


class MessageOut(Camel):
    id: str
    role: Literal["user", "assistant"]
    text: str
    status: Literal["answered", "refused", "failed"]
    figures: list[Figure]
    figures_note: str | None = None
    drafts: list[ChatDraft]
    # FR-010-16: every answer carries the draft label.
    label: str | None = None
    created_at: datetime


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut]


async def _own(ctx: CopilotContext, conversation_id: str) -> dict[str, Any]:
    await ctx.cur.execute(
        "SELECT id, title, created_at, updated_at FROM copilot.conversations"
        " WHERE id = %s AND user_id = %s",
        (conversation_id, ctx.grant.user_id),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Conversation not found")
    return dict(row)


def _message(row: dict[str, Any]) -> MessageOut:
    answer = row["role"] == "assistant"
    figures = row["figures"] or []
    return MessageOut(
        id=row["id"],
        role=row["role"],
        text=row["text"],
        status=row["status"],
        figures=figures,
        figures_note=NO_FIGURES if answer and row["status"] == "answered" and not figures else None,
        drafts=row["drafts"] or [],
        label=LABEL if answer else None,
        created_at=row["created_at"],
    )


@router.get(
    "/conversations",
    response_model=ConversationsOut,
    response_model_by_alias=True,
    summary="The person's own conversations, last used first (FR-010-12)",
)
async def list_conversations(
    ctx: Context,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationsOut:
    ctx.require(COPILOT, USE)
    user = ctx.grant.user_id
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM copilot.conversations WHERE user_id = %s", (user,)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        "SELECT id, title, created_at, updated_at FROM copilot.conversations WHERE user_id = %s"
        " ORDER BY updated_at DESC, id DESC LIMIT %s OFFSET %s",
        (user, limit, offset),
    )
    items = [ConversationOut(**row) for row in await ctx.cur.fetchall()]
    return ConversationsOut(items=items, total=total)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailOut,
    response_model_by_alias=True,
    summary="One of the person's conversations with its messages in order",
    responses={404: {"description": "Not the person's conversation"}},
)
async def get_conversation(conversation_id: ConversationId, ctx: Context) -> ConversationDetailOut:
    ctx.require(COPILOT, USE)
    conversation = await _own(ctx, conversation_id)
    await ctx.cur.execute(
        "SELECT id, role, text, status, figures, drafts, created_at FROM copilot.messages"
        " WHERE conversation_id = %s ORDER BY created_at, id LIMIT %s",
        (conversation_id, MAX_MESSAGES),
    )
    messages = [_message(dict(row)) for row in await ctx.cur.fetchall()]
    return ConversationDetailOut(**conversation, messages=messages)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=204,
    response_class=Response,
    summary="Delete one of the person's conversations at once (FR-010-12)",
    responses={404: {"description": "Not the person's conversation"}},
)
async def delete_conversation(conversation_id: ConversationId, ctx: Context) -> Response:
    ctx.require(COPILOT, USE)
    await ctx.cur.execute(
        "DELETE FROM copilot.conversations WHERE id = %s AND user_id = %s",
        (conversation_id, ctx.grant.user_id),
    )
    if ctx.cur.rowcount == 0:
        raise ApiError(404, "not_found", "Conversation not found")
    return Response(status_code=204)
