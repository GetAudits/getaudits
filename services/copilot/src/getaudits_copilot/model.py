"""The one place that calls a model (feature 010 T1; plan A2, A3, A4; research R1, R6, R9).

`ModelClient` is the protocol every route uses. `BedrockModelClient` calls Claude on Amazon
Bedrock through the Messages API endpoint (`AsyncAnthropicBedrockMantle`), signed with the
standard AWS credential chain (the Lambda role); `ScriptedModelClient` answers from a script and
is what tests and the local stack use, so no test ever calls a real model.

Request settings (plan A4): thinking is left at the model's default (adaptive; Opus 5.5 cannot
turn it off) and depth is set with `effort`; the fixed system prompt is cached; results that
must match a shape use structured outputs (`output_config.format`), because forced tool choice
is refused on this model. A reply that stopped with `refusal` is returned as such; the caller
decides what the person sees (FR-010-17). Server-side fallbacks are not offered on this
endpoint (research R6), so there are none.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

log = logging.getLogger("getaudits_copilot.model")

Effort = Literal["low", "medium", "high"]


class ModelUnavailableError(Exception):
    """The model could not be reached or refused the call for a reason of its own (not a
    content refusal): the service answers 503 `ai_unavailable`."""


@dataclass(frozen=True)
class ModelRequest:
    system: str
    messages: list[dict[str, Any]]
    max_tokens: int
    effort: Effort = "low"
    tools: list[dict[str, Any]] | None = None
    # A JSON schema the answer must match (structured outputs), or None for free text.
    schema: dict[str, Any] | None = None


@dataclass(frozen=True)
class ModelReply:
    # Content blocks as plain dicts (`{"type": "text", "text": ...}`, `{"type": "tool_use", ...}`).
    content: list[dict[str, Any]]
    stop_reason: str
    input_tokens: int
    output_tokens: int

    @property
    def text(self) -> str:
        return "".join(b.get("text", "") for b in self.content if b.get("type") == "text")

    @property
    def tool_uses(self) -> list[dict[str, Any]]:
        return [b for b in self.content if b.get("type") == "tool_use"]

    @property
    def tokens(self) -> int:
        return self.input_tokens + self.output_tokens


class ModelClient(Protocol):
    async def create(self, request: ModelRequest) -> ModelReply:
        """One call; the whole reply."""
        ...

    def stream(self, request: ModelRequest) -> AsyncIterator[str | ModelReply]:
        """One call, streamed: text pieces as they are written, then the whole reply last."""
        ...


def request_body(request: ModelRequest, model: str) -> dict[str, Any]:
    """The Messages API body for a request (also what tests read to check what is sent)."""
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": request.max_tokens,
        # The system prompt is fixed text, so it is cached across requests (plan A4).
        "system": [
            {"type": "text", "text": request.system, "cache_control": {"type": "ephemeral"}}
        ],
        "messages": request.messages,
    }
    output_config: dict[str, Any] = {"effort": request.effort}
    if request.schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": request.schema}
    body["output_config"] = output_config
    if request.tools:
        body["tools"] = request.tools
        body["tool_choice"] = {"type": "auto"}
    return body


def _usage_tokens(usage: Any) -> tuple[int, int]:
    """Input (including cache reads and writes) and output tokens, for the allowance."""
    cached = (getattr(usage, "cache_read_input_tokens", None) or 0) + (
        getattr(usage, "cache_creation_input_tokens", None) or 0
    )
    return usage.input_tokens + cached, usage.output_tokens


def _reply_of(message: Any) -> ModelReply:
    blocks = [
        b.model_dump(mode="json", exclude_none=True)
        for b in message.content
        if b.type in ("text", "tool_use")
    ]
    input_tokens, output_tokens = _usage_tokens(message.usage)
    # Where inference ran, as the endpoint reports it: logged so an operator can confirm it
    # stays in the configured geography (spec Q3; runbook check).
    log.info(
        "model reply",
        extra={
            "stop_reason": message.stop_reason,
            "inference_geo": getattr(message.usage, "inference_geo", None),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        },
    )
    return ModelReply(blocks, message.stop_reason or "end_turn", input_tokens, output_tokens)


class BedrockModelClient:
    """Claude on Amazon Bedrock (production; plan A2)."""

    def __init__(self, *, model: str, region: str, client: Any | None = None) -> None:
        self.model = model
        if client is None:
            from anthropic import AsyncAnthropicBedrockMantle

            client = AsyncAnthropicBedrockMantle(aws_region=region)
        self._client = client

    async def create(self, request: ModelRequest) -> ModelReply:
        from anthropic import APIError

        try:
            message = await self._client.messages.create(**request_body(request, self.model))
        except APIError as exc:
            log.warning("model call failed", extra={"error": type(exc).__name__})
            raise ModelUnavailableError(type(exc).__name__) from exc
        return _reply_of(message)

    async def stream(self, request: ModelRequest) -> AsyncIterator[str | ModelReply]:
        from anthropic import APIError

        try:
            async with self._client.messages.stream(**request_body(request, self.model)) as s:
                async for piece in s.text_stream:
                    yield piece
                message = await s.get_final_message()
        except APIError as exc:
            log.warning("model stream failed", extra={"error": type(exc).__name__})
            raise ModelUnavailableError(type(exc).__name__) from exc
        yield _reply_of(message)


Script = Callable[[ModelRequest], ModelReply]


def text_reply(text: str, *, tokens: tuple[int, int] = (100, 50)) -> ModelReply:
    return ModelReply([{"type": "text", "text": text}], "end_turn", *tokens)


def json_reply(value: Any, *, tokens: tuple[int, int] = (100, 50)) -> ModelReply:
    return text_reply(json.dumps(value), tokens=tokens)


@dataclass
class ScriptedModelClient:
    """Answers from a script: a list of replies used in turn, or a function of the request.

    Keeps every request it was given, so tests can check exactly what would be sent (AC-010-05).
    """

    replies: list[ModelReply] = field(default_factory=list)
    script: Script | None = None
    requests: list[ModelRequest] = field(default_factory=list)
    model: str = "scripted"

    def _next(self, request: ModelRequest) -> ModelReply:
        self.requests.append(request)
        if self.script is not None:
            return self.script(request)
        if not self.replies:
            raise ModelUnavailableError("the script has no more replies")
        return self.replies.pop(0)

    async def create(self, request: ModelRequest) -> ModelReply:
        return self._next(request)

    async def stream(self, request: ModelRequest) -> AsyncIterator[str | ModelReply]:
        reply = self._next(request)
        words = reply.text.split(" ") if reply.stop_reason != "refusal" else []
        for i, word in enumerate(words):
            yield word if i == 0 else f" {word}"
        yield reply

    @classmethod
    def from_file(cls, path: Path) -> ScriptedModelClient:
        """The local stack's script, one of:

        - `{"replies": [<text or JSON value>, ...]}`: used in turn, then the last one again (so a
          demo never runs out);
        - `{"kinds": {"draft": <JSON>, "insights": <JSON>, "chat": [<reply>, ...]}}`: answers by
          what is asked (010 T13), so the end to end specs do not depend on call order. A draft
          (Create with AI, Convert document, a chat draft card) gets `draft`, AI insights get
          `insights`, and a Copilot answer gets the chat reply for its step: the first after the
          question, the next after each tool result. A chat reply is text or
          `{"toolUse": {"name": ..., "input": {...}}}`.
        """
        data = json.loads(path.read_text(encoding="utf-8"))
        if "kinds" in data:
            return cls(script=_by_kind(data["kinds"]))
        values = data["replies"]
        replies = [text_reply(v) if isinstance(v, str) else json_reply(v) for v in values]
        last = replies[-1] if replies else text_reply("No answer is scripted.")
        state = {"i": 0}

        def script(_: ModelRequest) -> ModelReply:
            i = state["i"]
            state["i"] += 1
            return replies[i] if i < len(replies) else last

        return cls(script=script)


def _chat_reply(value: Any, n: int) -> ModelReply:
    if isinstance(value, dict) and "toolUse" in value:
        use = value["toolUse"]
        block = {
            "type": "tool_use",
            "id": f"scripted-{n}",
            "name": use["name"],
            "input": use["input"],
        }
        return ModelReply([block], "tool_use", 100, 50)
    return text_reply(value) if isinstance(value, str) else json_reply(value)


def _chat_step(messages: list[dict[str, Any]]) -> int:
    """How many tool results follow the person's question: 0 for the first call."""
    step = 0
    for message in reversed(messages):
        content = message.get("content")
        if message.get("role") != "user":
            continue
        if isinstance(content, list) and any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in content
        ):
            step += 1
            continue
        break
    return step


def _by_kind(kinds: dict[str, Any]) -> Script:
    chat = list(kinds.get("chat") or ["No answer is scripted."])

    def script(request: ModelRequest) -> ModelReply:
        if request.schema is not None:
            kind = "insights" if "observations" in request.schema.get("properties", {}) else "draft"
            if kind not in kinds:
                return text_reply(f"No {kind} is scripted.")
            return json_reply(kinds[kind])
        step = min(_chat_step(request.messages), len(chat) - 1)
        return _chat_reply(chat[step], step)

    return script


def client_for(backend: str, *, model: str, region: str, script_file: str | None) -> ModelClient:
    """The client the settings ask for (plan A3)."""
    if backend == "bedrock":
        return BedrockModelClient(model=model, region=region)
    if backend == "scripted":
        if script_file:
            return ScriptedModelClient.from_file(Path(script_file))
        return ScriptedModelClient(script=lambda _: text_reply("No answer is scripted."))
    raise ValueError(f"unknown AI backend: {backend}")
