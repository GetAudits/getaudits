"""010 T7: Copilot answers (FR-010-03, 10, 11, 14, 16, 17; AC-010-04, 05, 06, 08; plan A6, A7).

The model is scripted and analytics is a fake internal function: no test calls a real model.
"""

import json

import pytest
from getaudits_copilot import notice
from getaudits_copilot.model import ModelReply, text_reply
from getaudits_copilot.tools import DRAFT_TOOL, TOOLS
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalRefusal

CHAT = "/api/copilot/chat"
NORTH, SOUTH = "b" * 32, "d" * 32


def ai_on(api) -> str:
    tenant = new_id()
    r = api.client.put(
        "/api/copilot/ai-settings",
        json={"enabled": True, "noticeVersion": notice.VERSION},
        headers=api.as_user(tenant, ai_settings=("view", "edit")),
    )
    assert r.status_code == 200
    return tenant


@pytest.fixture
def script(model):
    model.requests.clear()
    model.replies.clear()
    yield model.replies
    model.replies.clear()


def tool_use(name: str, args: dict, uid: str = "t1", tokens=(300, 40)) -> ModelReply:
    return ModelReply(
        [
            {"type": "text", "text": "Let me look. "},
            {"type": "tool_use", "id": uid, "name": name, "input": args},
        ],
        "tool_use",
        *tokens,
    )


def ask(api, headers, text, conversation=None) -> list[dict]:
    body = {"text": text, **({"conversationId": conversation} if conversation else {})}
    r = api.client.post(CHAT, json=body, headers=headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in r.text.splitlines() if line]


def done(events) -> dict:
    assert events[-1]["type"] == "done", events
    return events[-1]


def shown(events) -> str:
    """What the page shows: text since the last reset."""
    text = ""
    for e in events:
        if e["type"] == "reset":
            text = ""
        elif e["type"] == "text":
            text += e["text"]
    return text


LOWEST = {
    "groupBy": "location",
    "items": [
        {"id": NORTH, "name": "North", "averageScore": 60.0, "completed": 1},
        {"id": SOUTH, "name": "South", "averageScore": 80.0, "completed": 1},
    ],
    "total": {"completed": 2, "averageScore": 70.0},
}
FILTERS = {"from": "2027-01-01", "to": "2027-01-06", "companyIds": [], "checklistIds": []}


def test_ac_010_04_figures_from_the_persons_scope_with_links(stack, model, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    analytics.answers["audit_results"] = LOWEST
    script += [
        tool_use("audit_results", {"groupBy": "location", **FILTERS, "locationIds": []}),
        text_reply("The lowest scoring location is North at 60. South scored 80."),
    ]
    events = ask(api, api.as_user(tenant), "Which locations scored lowest this month?")
    start, end = events[0], done(events)
    assert (
        start["type"] == "start" and start["title"] == "Which locations scored lowest this month?"
    )
    assert {"type": "tool", "name": "audit_results"} in events
    assert end["status"] == "answered"
    assert end["text"] == shown(events)
    assert "North at 60" in end["text"]
    assert end["label"] == "AI draft. Check it before you rely on it."
    [figure] = end["figures"]
    assert figure["link"] == "/analytics/summary?groupBy=location&from=2027-01-01&to=2027-01-06"
    assert figure["label"] == "Audit results by location, 2027-01-01 to 2027-01-06"
    # Analytics was asked with the person's own grant, which carries their scope (R10).
    [names_call, (op, called_tenant, args)] = analytics.calls
    assert names_call[0] == "people_names"
    assert (op, called_tenant) == ("audit_results", tenant)
    assert isinstance(args["grant"], str) and args["grant"].count(".") == 2
    assert args["query"] == {"from": ["2027-01-01"], "to": ["2027-01-06"]}
    # The figures went back to the model as the tool result; read tools only, strict.
    second = model.requests[1]
    result = second.messages[-1]["content"][0]
    assert result["type"] == "tool_result" and "North" in result["content"]
    # Read tools, and the draft card for a person who may create checklists (T8).
    assert second.tools == [*TOOLS, DRAFT_TOOL] and all(t["strict"] for t in second.tools)
    assert second.effort == "low"


def test_an_answer_without_figures_says_so(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(text_reply("Copilot answers questions about your audits."))
    end = done(ask(api, api.as_user(tenant), "What can you do?"))
    assert end["figures"] == [] and end["figuresNote"] == "This answer used no figures."


def test_ac_010_05_no_contact_details_or_names_are_sent(stack, model, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    analytics.answers["people_names"] = ["Grace Hopper"]
    analytics.answers["audit_results"] = {
        "items": [{"id": NORTH, "name": "North", "note": "Call 0123 456 7890 or g@x.org"}]
    }
    script += [
        tool_use("audit_results", {"groupBy": "location", **FILTERS, "locationIds": []}),
        # Names are numbered by name: Ada Lovelace (the person) is Person 1, Grace Hopper 2.
        text_reply("Person 2 audited North."),
    ]
    question = "How did Grace Hopper do? Mail ada@example.com or ring +44 20 7946 0000."
    events = ask(api, api.as_user(tenant), question)
    sent = json.dumps([r.messages for r in model.requests])
    for secret in ("Grace", "Hopper", "Lovelace", "ada@example.com", "7946", "g@x.org", "456 7890"):
        assert secret not in sent, secret
    assert "Person" in sent and "[email removed]" in sent and "[phone removed]" in sent
    # The page shows the real names again.
    assert "Grace Hopper audited North" in done(events)["text"]


def test_ac_010_06_a_claim_is_never_shown_and_is_rewritten_once(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    script += [
        text_reply("Your sites look good. North is fully compliant. More text."),
        text_reply("North scored well this month."),
    ]
    events = ask(api, api.as_user(tenant), "Are my sites good?")
    assert not any("compliant" in e.get("text", "") for e in events)
    assert {"type": "reset"} in events
    end = done(events)
    assert (end["status"], end["text"]) == ("answered", "North scored well this month.")
    assert "compliant" in model.requests[1].messages[-1]["content"]


def test_a_second_claim_is_replaced_with_the_refusal(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    script += [text_reply("All certified. "), text_reply("Still certified.")]
    end = done(ask(api, api.as_user(tenant), "Are we certified?"))
    assert (end["status"], end["text"]) == ("refused", "Copilot could not help with that request.")


def test_fr_010_17_a_declined_question_is_said_plainly_and_counted(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(ModelReply([], "refusal", 70, 0))
    end = done(ask(api, api.as_user(tenant), "Something odd"))
    assert (end["status"], end["text"]) == ("refused", "Copilot could not help with that request.")
    usage = api.client.get(
        "/api/copilot/ai-settings", headers=api.as_user(tenant, ai_settings=("view",))
    ).json()["usage"]
    assert usage["used"] == 70


def test_tokens_of_every_call_are_counted(stack, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    analytics.answers["audit_results"] = LOWEST
    script += [
        tool_use("audit_results", {"groupBy": "location", **FILTERS, "locationIds": []}),
        text_reply("North is lowest.", tokens=(500, 20)),
    ]
    ask(api, api.as_user(tenant), "Lowest?")
    usage = api.client.get(
        "/api/copilot/ai-settings", headers=api.as_user(tenant, ai_settings=("view",))
    ).json()["usage"]
    assert usage["used"] == 300 + 40 + 500 + 20


def test_figures_the_person_cannot_see_are_not_available(stack, model, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    analytics.answers["actions_summary"] = InternalRefusal("forbidden", "Not allowed")
    script += [
        tool_use("actions_summary", {**FILTERS, "locationIds": []}),
        text_reply("Those figures are not available to you."),
    ]
    end = done(ask(api, api.as_user(tenant), "Which actions are overdue?"))
    assert end["figures"] == []
    result = model.requests[1].messages[-1]["content"][0]
    assert result["is_error"] is True and "does not have access" in result["content"]


def test_at_most_six_tool_calls_an_answer(stack, model, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    analytics.answers["list_checklists"] = {"checklists": []}
    script += [tool_use("list_checklists", {}, uid=f"t{i}") for i in range(7)]
    script.append(text_reply("Done."))
    end = done(ask(api, api.as_user(tenant), "Loop please"))
    assert len([c for c in analytics.calls if c[0] == "list_checklists"]) == 6
    last_result = model.requests[7].messages[-1]["content"][0]
    assert last_result["is_error"] is True
    assert end["status"] == "answered"


def test_a_conversation_continues_with_its_history(stack, model, script, migrated_db):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    script += [text_reply("North is lowest."), text_reply("South is next.")]
    first = ask(api, me, "Lowest?")
    cid = first[0]["conversationId"]
    second = ask(api, me, "And next?", conversation=cid)
    assert second[0]["conversationId"] == cid
    history = model.requests[1].messages
    assert [m["role"] for m in history] == ["user", "assistant", "user"]
    assert history[1]["content"] == "North is lowest."
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT role, text, status FROM copilot.messages WHERE conversation_id = %s"
            " ORDER BY created_at, id",
            (cid,),
        ).fetchall()
    assert rows == [
        ("user", "Lowest?", "answered"),
        ("assistant", "North is lowest.", "answered"),
        ("user", "And next?", "answered"),
        ("assistant", "South is next.", "answered"),
    ]


def test_ac_010_08_another_persons_conversation_is_not_found(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(text_reply("Hello."))
    cid = ask(api, api.as_user(tenant), "Hi")[0]["conversationId"]
    other = api.as_user(tenant, user_id="2" * 32)
    r = api.client.post(CHAT, json={"text": "Hi", "conversationId": cid}, headers=other)
    assert r.status_code == 404
    elsewhere = api.as_user(ai_on(api))
    r = api.client.post(CHAT, json={"text": "Hi", "conversationId": cid}, headers=elsewhere)
    assert r.status_code == 404


def test_an_unreachable_model_ends_the_stream_with_an_error(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    events = ask(api, api.as_user(tenant), "Anything")  # nothing scripted
    assert events[-1] == {
        "type": "error",
        "code": "ai_unavailable",
        "message": "The AI service cannot be reached. Try again later.",
    }


def test_chat_needs_copilot_access_and_ai_on(stack, script):
    api = stack["api"]
    off = api.client.post(CHAT, json={"text": "Hi"}, headers=api.as_user(new_id()))
    assert off.status_code == 403 and off.json()["error"]["code"] == "ai_disabled"
    tenant = ai_on(api)
    blocked = api.client.post(CHAT, json={"text": "Hi"}, headers=api.as_user(tenant, copilot=()))
    assert blocked.status_code == 403
    for bad in ({"text": ""}, {"text": "x" * 2001}, {"text": "Hi", "conversationId": "x"}):
        assert api.client.post(CHAT, json=bad, headers=api.as_user(tenant)).status_code == 422
    assert script == []
