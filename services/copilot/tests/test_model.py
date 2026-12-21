"""010 T1: the model client (plan A2, A3, A4). No test calls a real model."""

import json
from types import SimpleNamespace

import pytest
from anthropic import APIConnectionError
from getaudits_copilot.model import (
    BedrockModelClient,
    ModelRequest,
    ModelUnavailableError,
    ScriptedModelClient,
    client_for,
    json_reply,
    request_body,
    text_reply,
)
from getaudits_copilot.settings import DEFAULT_MODEL, CopilotSettings

pytestmark = pytest.mark.anyio

# Placeholders, not real regions: real ones are deployment configuration (infra test rule).
REGION = "zz-service-1"
AI_REGION = "zz-model-1"
SCHEMA = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}


def ask(**over) -> ModelRequest:
    return ModelRequest(
        system="Rules.",
        messages=[{"role": "user", "content": "Hello"}],
        max_tokens=4000,
        **over,
    )


def test_defaults_are_opus_5_5_in_an_eu_in_region_only_region():
    """Plan A2 settled in T1: Opus 5.5 (spec Q4); the region is deployment configuration."""
    assert DEFAULT_MODEL == "anthropic.claude-opus-5-5"
    settings = CopilotSettings(
        database_url="postgresql://x/y",
        region=REGION,
        cognito_issuer="i",
        cognito_client_id="c",
        jwks_url="j",
        access_jwks_url="k",
    )
    assert settings.ai_backend == "scripted"
    assert (settings.ai_model, settings.model_region()) == (DEFAULT_MODEL, REGION)
    assert settings.model_copy(update={"ai_region": AI_REGION}).model_region() == AI_REGION


def test_request_body_caches_the_system_prompt_and_sets_effort():
    body = request_body(ask(effort="medium"), "anthropic.claude-opus-5-5")
    assert body["model"] == "anthropic.claude-opus-5-5"
    assert body["max_tokens"] == 4000
    assert body["system"] == [
        {"type": "text", "text": "Rules.", "cache_control": {"type": "ephemeral"}}
    ]
    assert body["output_config"] == {"effort": "medium"}
    # Thinking is left at the model's default (it cannot be turned off; plan A4).
    assert "thinking" not in body
    assert "tools" not in body and "tool_choice" not in body


def test_request_body_uses_structured_output_and_auto_tool_choice():
    tools = [{"name": "list_checklists", "input_schema": {"type": "object"}, "strict": True}]
    body = request_body(ask(schema=SCHEMA, tools=tools), "m")
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}
    # Forced tool choice is refused on this model (research R9): always auto.
    assert body["tool_choice"] == {"type": "auto"}
    assert body["tools"] == tools


class FakeMessages:
    def __init__(self, message=None, error: Exception | None = None) -> None:
        self.message = message
        self.error = error
        self.bodies: list[dict] = []

    async def create(self, **body):
        self.bodies.append(body)
        if self.error:
            raise self.error
        return self.message


def message(stop_reason: str = "end_turn"):
    usage = SimpleNamespace(
        input_tokens=120,
        output_tokens=30,
        cache_read_input_tokens=1000,
        cache_creation_input_tokens=None,
        inference_geo="eu",
    )
    text = SimpleNamespace(
        type="text", model_dump=lambda **_: {"type": "text", "text": "Five audits."}
    )
    thinking = SimpleNamespace(type="thinking", model_dump=lambda **_: {"type": "thinking"})
    return SimpleNamespace(content=[thinking, text], stop_reason=stop_reason, usage=usage)


async def test_bedrock_client_sends_the_body_and_counts_cached_tokens():
    fake = FakeMessages(message())
    client = BedrockModelClient(
        model="anthropic.claude-opus-5-5",
        region=AI_REGION,
        client=SimpleNamespace(messages=fake),
    )
    reply = await client.create(ask())
    assert fake.bodies == [request_body(ask(), "anthropic.claude-opus-5-5")]
    # Thinking blocks are not kept; cache reads count towards the allowance (plan A9).
    assert reply.content == [{"type": "text", "text": "Five audits."}]
    assert (reply.input_tokens, reply.output_tokens, reply.tokens) == (1120, 30, 1150)
    assert reply.text == "Five audits."


async def test_bedrock_client_returns_a_refusal_as_such():
    fake = FakeMessages(message("refusal"))
    client = BedrockModelClient(model="m", region=AI_REGION, client=SimpleNamespace(messages=fake))
    assert (await client.create(ask())).stop_reason == "refusal"


async def test_bedrock_client_failure_is_unavailable():
    import httpx2

    error = APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
    fake = FakeMessages(error=error)
    client = BedrockModelClient(model="m", region=AI_REGION, client=SimpleNamespace(messages=fake))
    with pytest.raises(ModelUnavailableError):
        await client.create(ask())


def test_the_real_client_targets_the_regional_endpoint():
    """The Messages API endpoint of the configured region, signed with the AWS credentials."""
    client = BedrockModelClient(model="m", region=AI_REGION)
    assert str(client._client.base_url) == f"https://bedrock-mantle.{AI_REGION}.api.aws/anthropic/"


async def test_scripted_client_keeps_requests_and_streams_words():
    scripted = ScriptedModelClient(replies=[text_reply("Two audits failed.")])
    pieces = [p async for p in scripted.stream(ask())]
    assert pieces[:-1] == ["Two", " audits", " failed."]
    assert pieces[-1].text == "Two audits failed."
    assert scripted.requests == [ask()]
    with pytest.raises(ModelUnavailableError):
        await scripted.create(ask())


async def test_scripted_refusal_streams_no_text():
    refusal = text_reply("")
    refusal = type(refusal)([], "refusal", 10, 0)
    pieces = [p async for p in ScriptedModelClient(replies=[refusal]).stream(ask())]
    assert len(pieces) == 1 and pieces[0].stop_reason == "refusal"


async def test_scripted_client_from_file_repeats_the_last_reply(tmp_path):
    path = tmp_path / "script.json"
    path.write_text(json.dumps({"replies": ["First.", {"title": "Fire safety"}]}))
    scripted = client_for("scripted", model="m", region="r", script_file=str(path))
    assert (await scripted.create(ask())).text == "First."
    second = await scripted.create(ask())
    assert json.loads(second.text) == {"title": "Fire safety"}
    assert (await scripted.create(ask())).text == second.text
    assert json_reply({"a": 1}).text == '{"a": 1}'


async def test_t13_scripted_client_answers_by_kind(tmp_path):
    """The end to end script: drafts, insights and each step of a Copilot answer, in any order."""
    from getaudits_copilot.routes.insights import SCHEMA as INSIGHTS_SCHEMA

    path = tmp_path / "script.json"
    kinds = {
        "draft": {"name": "Fire safety"},
        "insights": {"observations": []},
        "chat": [{"toolUse": {"name": "audit_results", "input": {"groupBy": "location"}}}, "Done."],
    }
    path.write_text(json.dumps({"kinds": kinds}))
    scripted = client_for("scripted", model="m", region="r", script_file=str(path))

    def asked(schema=None, messages=None) -> ModelRequest:
        return ModelRequest(
            system="s",
            messages=messages or [{"role": "user", "content": "Lowest scores?"}],
            max_tokens=100,
            schema=schema,
        )

    assert json.loads((await scripted.create(asked(INSIGHTS_SCHEMA))).text) == kinds["insights"]
    assert json.loads((await scripted.create(asked({"properties": {}}))).text) == kinds["draft"]
    first = await scripted.create(asked())
    [use] = first.tool_uses
    assert first.stop_reason == "tool_use"
    assert (use["name"], use["input"]) == ("audit_results", {"groupBy": "location"})
    after = [
        {"role": "user", "content": "Lowest scores?"},
        {"role": "assistant", "content": first.content},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": use["id"]}]},
    ]
    assert (await scripted.create(asked(messages=after))).text == "Done."
    # Past the last step the last reply is used again; a new question starts at the first.
    assert (await scripted.create(asked(messages=[*after, *after[1:]]))).text == "Done."
    later = [*after, {"role": "assistant", "content": "Done."}, after[0]]
    assert (await scripted.create(asked(messages=later))).stop_reason == "tool_use"


def test_unknown_backend_is_refused():
    with pytest.raises(ValueError, match="unknown AI backend"):
        client_for("other", model="m", region="r", script_file=None)
