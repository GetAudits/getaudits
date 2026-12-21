"""Copilot answers (feature 010 T7; FR-010-10, 11, 14, 16, 17; AC-010-04, 05, 06; plan A4, A6,
A7).

`POST /chat` takes the person's question (and the conversation it continues) and answers as a
stream of JSON lines (`application/x-ndjson`):

- `{"type": "start", "conversationId", "title"}` first;
- `{"type": "text", "text"}` pieces as the answer is written; `{"type": "tool", "name"}` when
  Copilot reads figures; `{"type": "reset"}` when the text so far is withdrawn (it broke the
  wording rules, so it is written again once, then replaced with the refusal text);
- `{"type": "done", "messageId", "status", "text", "figures", "drafts", "label"}` last: the
  whole answer with the figures used (each a label and a link to the page with the same filters)
  and any checklist draft cards (T8, FR-010-13), or
  `{"type": "error", "code", "message"}` when the model cannot be reached.

Before anything is sent, emails, phone numbers and people's names are taken out (FR-010-03,
`privacy.Redactor`); the names are put back in what the page shows. Text is released a sentence
at a time, after the wording check, so a claim word is never shown (AC-010-06).

The question is saved and the request counted (FR-010-04) in the request's transaction; the
answer, its figures and the tokens used are saved in a second one when the stream ends, also when
the person leaves early.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from getaudits_shared.access_grant import HEADER
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalCallError, InternalRefusal
from getaudits_shared.wording import wording_problems
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

from getaudits_copilot import drafts, prompts
from getaudits_copilot.access import (
    CHECKLISTS,
    COPILOT,
    CREATE_CHECKLIST,
    USE,
    Context,
    CopilotContext,
)
from getaudits_copilot.guard import before_model
from getaudits_copilot.model import ModelReply, ModelRequest, ModelUnavailableError
from getaudits_copilot.privacy import Redactor
from getaudits_copilot.routes.conversations import NO_FIGURES, ChatDraft
from getaudits_copilot.routes.drafts import LABEL, NO_DRAFT, REFUSED, Camel, draft_out
from getaudits_copilot.routes.drafts import MAX_TOKENS as DRAFT_TOKENS
from getaudits_copilot.tools import DRAFT_TOOL, TOOLS, ToolResult, run_tool
from getaudits_copilot.usage import record_usage

log = logging.getLogger("getaudits_copilot.chat")
router = APIRouter(tags=["copilot"])

MAX_TOKENS = 4_000
MAX_TOOL_CALLS = 6  # plan A6
MAX_MODEL_CALLS = MAX_TOOL_CALLS + 2
HISTORY = 20  # earlier messages sent with a question
TITLE = 120
UNAVAILABLE = "The AI service cannot be reached. Try again later."
_SENTENCE = re.compile(r"[.!?:](\s)|\n")


class ChatIn(Camel):
    conversation_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        max_length=2000
    )


class _Unsafe(Exception):  # noqa: N818  (a withdrawn answer, not a fault)
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class _Gate:
    """Releases the answer a sentence at a time, each after the wording check on everything
    released so far plus the sentence."""

    def __init__(self) -> None:
        self.released = ""
        self.pending = ""

    def _check(self, text: str) -> None:
        problems = [m for _, m in wording_problems([self.released + text])]
        if problems:
            raise _Unsafe(problems)

    def feed(self, piece: str) -> str:
        self.pending += piece
        cut = None
        for m in _SENTENCE.finditer(self.pending):
            cut = m.end()
        if cut is None:
            return ""
        ready, self.pending = self.pending[:cut], self.pending[cut:]
        self._check(ready)
        self.released += ready
        return ready

    def flush(self) -> str:
        ready, self.pending = self.pending, ""
        if ready:
            self._check(ready)
            self.released += ready
        return ready


def _line(event: dict[str, Any]) -> bytes:
    return (json.dumps(event, default=str, separators=(",", ":")) + "\n").encode()


async def people_names(request: Request, ctx: CopilotContext, grant: str) -> list[str]:
    """People's names to keep out of the request: the person's own and those analytics shows
    them. Without analytics only the person's own name is known."""
    names = [ctx.grant.user_name]
    analytics = request.app.state.analytics
    if analytics is not None:
        try:
            names += await analytics.call("people_names", ctx.tenant_id, grant=grant)
        except (InternalCallError, InternalRefusal):
            log.warning("people names unavailable", extra={"tenant": ctx.tenant_id})
    return names


async def _conversation(ctx: CopilotContext, body: ChatIn) -> tuple[str, str, list[dict], datetime]:
    """The conversation the question belongs to (new or the person's own), its last messages,
    oldest first, and the time the question is saved at: after every message already in it."""
    user = ctx.grant.user_id
    if body.conversation_id is None:
        cid, title = new_id(), " ".join(body.text.split())[:TITLE]
        await ctx.cur.execute(
            "INSERT INTO copilot.conversations (id, tenant_id, user_id, title, created_at,"
            " updated_at) VALUES (%s, %s, %s, %s, %s, %s)",
            (cid, ctx.tenant_id, user, title, ctx.now, ctx.now),
        )
        return cid, title, [], ctx.now
    await ctx.cur.execute(
        "SELECT id, title FROM copilot.conversations WHERE id = %s AND user_id = %s FOR UPDATE",
        (body.conversation_id, user),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Conversation not found")
    await ctx.cur.execute(
        "SELECT role, text FROM (SELECT role, text, created_at, id FROM copilot.messages"
        " WHERE conversation_id = %s AND status = 'answered'"
        " ORDER BY created_at DESC, id DESC LIMIT %s) m ORDER BY created_at, id",
        (row["id"], HISTORY),
    )
    history = [dict(r) for r in await ctx.cur.fetchall()]
    await ctx.cur.execute(
        "SELECT max(created_at) AS last FROM copilot.messages WHERE conversation_id = %s",
        (row["id"],),
    )
    last = (await ctx.cur.fetchone())["last"]
    asked_at = ctx.now if last is None else max(ctx.now, last + timedelta(microseconds=1))
    await ctx.cur.execute(
        "UPDATE copilot.conversations SET updated_at = %s WHERE id = %s", (ctx.now, row["id"])
    )
    return row["id"], row["title"], history, asked_at


@router.post(
    "/chat",
    summary="Ask Copilot; the answer streams as JSON lines (FR-010-10, 11)",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"application/x-ndjson": {}}, "description": "Answer events"},
        403: {"description": "No Copilot access, or AI is off"},
        404: {"description": "The conversation is not the person's"},
        429: {"description": "The allowance is used or the per person limit reached"},
    },
)
async def chat(body: ChatIn, ctx: Context, request: Request) -> StreamingResponse:
    ctx.require(COPILOT, USE)
    await before_model(ctx, request)
    cid, title, history, asked_at = await _conversation(ctx, body)
    await ctx.cur.execute(
        "INSERT INTO copilot.messages (id, tenant_id, conversation_id, role, text, created_at)"
        " VALUES (%s, %s, %s, 'user', %s, %s)",
        (new_id(), ctx.tenant_id, cid, body.text, asked_at),
    )
    grant = request.headers.get(HEADER, "").strip()
    redactor = Redactor(await people_names(request, ctx, grant))
    messages: list[dict[str, Any]] = [
        {"role": m["role"], "content": redactor.text(m["text"])} for m in history
    ]
    messages.append(
        {
            "role": "user",
            "content": f"Today is {ctx.now.date().isoformat()}.\n\n" + redactor.text(body.text),
        }
    )
    tools = TOOLS
    if ctx.capsules(CHECKLISTS, CREATE_CHECKLIST):
        tools = [*TOOLS, DRAFT_TOOL]
    answer = _Answer(request, ctx.tenant_id, grant, cid, redactor, asked_at, tools)
    return StreamingResponse(
        answer.events(title, messages),
        media_type="application/x-ndjson",
        headers={"x-request-id": ctx.request_id, "cache-control": "no-store"},
    )


class _Answer:
    """One answer, written after the request's transaction has committed."""

    def __init__(
        self,
        request: Request,
        tenant_id: str,
        grant: str,
        conversation_id: str,
        redactor: Redactor,
        asked_at: datetime,
        tools: list[dict[str, Any]],
    ) -> None:
        state = request.app.state
        self.model = state.model
        self.analytics = state.analytics
        self.pool = state.pool
        self.clock = state.clock
        self.allowance = state.monthly_tokens
        self.tenant_id = tenant_id
        self.asked_at = asked_at
        self.grant = grant
        self.conversation_id = conversation_id
        self.redactor = redactor
        self.message_id = new_id()
        self.tools = tools
        self.figures: list[dict[str, Any]] = []
        self.drafts: list[dict[str, Any]] = []
        self.input_tokens = 0
        self.output_tokens = 0
        self.tool_calls = 0
        self.text = ""
        self.status = "failed"

    def _count(self, reply: ModelReply) -> None:
        self.input_tokens += reply.input_tokens
        self.output_tokens += reply.output_tokens

    def _show(self, model_text: str) -> bytes | None:
        """A released piece, with real names back in, as a text event."""
        if not model_text:
            return None
        shown = self.redactor.restore(model_text)
        self.text += shown
        return _line({"type": "text", "text": shown})

    async def _tool(self, use: dict[str, Any]) -> dict[str, Any]:
        self.tool_calls += 1
        if self.tool_calls > MAX_TOOL_CALLS:
            result = ToolResult("No more figures can be read for this answer.", True, None)
        elif use.get("name") == DRAFT_TOOL["name"] and DRAFT_TOOL in self.tools:
            result = await self._draft(use.get("input"))
        else:
            result = await run_tool(
                self.analytics,
                self.tenant_id,
                self.grant,
                use.get("name", ""),
                use.get("input"),
                self.redactor,
            )
        if result.figure is not None and result.figure not in self.figures:
            self.figures.append(result.figure)
        block = {"type": "tool_result", "tool_use_id": use.get("id"), "content": result.content}
        if result.is_error:
            block["is_error"] = True
        return block

    async def _draft(self, args: Any) -> ToolResult:
        """A checklist draft card (FR-010-13), made and checked as Create with AI makes it (T4),
        one per answer. Its tokens count with the answer's."""
        if self.drafts:
            return ToolResult("This answer already has a draft; one draft per answer.", True, None)
        text = args.get("request") if isinstance(args, dict) else None
        if not isinstance(text, str) or not 10 <= len(text.strip()) <= 2000:
            return ToolResult("Describe the checklist in 10 to 2000 characters.", True, None)

        async def create(sent: list[dict[str, Any]]) -> ModelReply:
            reply = await self.model.create(
                ModelRequest(
                    system=prompts.DRAFT_SYSTEM,
                    messages=sent,
                    max_tokens=DRAFT_TOKENS,
                    effort="medium",
                    schema=drafts.DRAFT_SCHEMA,
                )
            )
            self._count(reply)
            return reply

        ask = f"Draft a checklist for this: {text.strip()}\n{prompts.SCORING['pass_fail']}"
        try:
            result = await drafts.ask_with_one_retry(
                create, [{"role": "user", "content": ask}], drafts.to_content
            )
        except ModelUnavailableError:
            return ToolResult("Drafts are not available right now.", True, None)
        if result == drafts.DECLINED:
            return ToolResult("That checklist cannot be drafted.", True, None)
        if result == drafts.NO_DRAFT:
            return ToolResult(NO_DRAFT, True, None)
        card = ChatDraft(**draft_out(result)).model_dump(by_alias=True, mode="json")
        self.drafts.append(card)
        return ToolResult(
            f'The draft "{card["name"]}" with {card["questionCount"]} questions in'
            f" {card['sectionCount']} sections is ready; the person sees it as a card with Open"
            " as draft.",
            False,
            None,
        )

    async def _rewrite(self, messages: list[dict[str, Any]], problems: list[str]) -> str | None:
        """The answer written again once without the words it broke the rules with; None when
        the second one breaks them too (A7)."""
        note = (
            "Your answer cannot be shown: "
            + "; ".join(problems[:10])
            + ". Write the whole answer again without these, using the figures you already have."
        )
        reply = await self.model.create(
            ModelRequest(
                system=prompts.CHAT_SYSTEM,
                messages=[*messages, {"role": "user", "content": note}],
                max_tokens=MAX_TOKENS,
                effort="low",
                tools=self.tools,
            )
        )
        self._count(reply)
        text = reply.text
        if reply.stop_reason in ("refusal", "tool_use") or not text.strip():
            return None
        if wording_problems([text]):
            return None
        return text

    async def _write(self, messages: list[dict[str, Any]]) -> AsyncIterator[bytes]:
        for _ in range(MAX_MODEL_CALLS):
            gate = _Gate()
            reply: ModelReply | None = None
            unsafe: list[str] | None = None
            async for piece in self.model.stream(
                ModelRequest(
                    system=prompts.CHAT_SYSTEM,
                    messages=messages,
                    max_tokens=MAX_TOKENS,
                    effort="low",
                    tools=self.tools,
                )
            ):
                if isinstance(piece, ModelReply):
                    reply = piece
                elif unsafe is None:
                    # After a broken rule nothing more is shown, but the stream is read to the
                    # end so its tokens are counted.
                    try:
                        if (event := self._show(gate.feed(piece))) is not None:
                            yield event
                    except _Unsafe as exc:
                        unsafe = exc.problems
            if reply is None:
                raise ModelUnavailableError("the stream ended without a reply")
            self._count(reply)
            if reply.stop_reason == "refusal":
                yield _line({"type": "reset"})
                self.text, self.status = REFUSED, "refused"
                yield _line({"type": "text", "text": REFUSED})
                return
            if unsafe is None:
                try:
                    if (event := self._show(gate.flush())) is not None:
                        yield event
                except _Unsafe as exc:
                    unsafe = exc.problems
            if unsafe is not None:
                yield _line({"type": "reset"})
                self.text = ""
                said = [b for b in reply.content if b.get("type") == "text"]
                if said:
                    messages = [*messages, {"role": "assistant", "content": said}]
                rewritten = await self._rewrite(messages, unsafe)
                if rewritten is None:
                    self.text, self.status = REFUSED, "refused"
                    yield _line({"type": "text", "text": REFUSED})
                    return
                self.status = "answered"
                if (event := self._show(rewritten)) is not None:
                    yield event
                return
            uses = reply.tool_uses
            if reply.stop_reason == "tool_use" and uses:
                results = []
                for use in uses:
                    yield _line({"type": "tool", "name": use.get("name")})
                    results.append(await self._tool(use))
                messages = [
                    *messages,
                    {"role": "assistant", "content": reply.content},
                    {"role": "user", "content": results},
                ]
                continue
            self.status = "answered"
            return
        # Still asking for figures after every call allowed: say so rather than loop.
        self.status = "answered"
        if event := self._show(" I could not finish reading the figures for this answer."):
            yield event

    async def events(self, title: str, messages: list[dict[str, Any]]) -> AsyncIterator[bytes]:
        yield _line({"type": "start", "conversationId": self.conversation_id, "title": title})
        failed = False
        try:
            async for event in self._write(messages):
                yield event
        except ModelUnavailableError:
            failed = True
            self.status, self.text = "failed", ""
            yield _line({"type": "error", "code": "ai_unavailable", "message": UNAVAILABLE})
        finally:
            # Saved also when the person leaves mid answer: the tokens were used.
            await asyncio.shield(self._save())
        if not failed:
            yield _line(
                {
                    "type": "done",
                    "messageId": self.message_id,
                    "status": self.status,
                    "text": self.text,
                    "figures": self.figures,
                    "figuresNote": None if self.figures else NO_FIGURES,
                    "drafts": self.drafts,
                    "label": LABEL,
                }
            )

    async def _save(self) -> None:
        # After the question, also on a clock that stands still (tests), so the order holds.
        now: datetime = max(self.clock(), self.asked_at + timedelta(microseconds=1))
        async with tenant_transaction(self.pool, self.tenant_id) as cur:
            await cur.execute(
                "INSERT INTO copilot.messages (id, tenant_id, conversation_id, role, text,"
                " figures, drafts, status, created_at)"
                " VALUES (%s, %s, %s, 'assistant', %s, %s, %s, %s, %s)",
                (
                    self.message_id,
                    self.tenant_id,
                    self.conversation_id,
                    self.text,
                    Jsonb(self.figures),
                    Jsonb(self.drafts),
                    self.status,
                    now,
                ),
            )
            if self.input_tokens or self.output_tokens:
                await record_usage(
                    cur,
                    now,
                    self.allowance,
                    input_tokens=self.input_tokens,
                    output_tokens=self.output_tokens,
                )
