"""010 T8: conversations, draft cards in chat and the daily sweep (FR-010-09, 12, 13; plan A15).

The model is scripted: no test calls a real model.
"""

from datetime import timedelta

import pytest
from getaudits_copilot.drafts import DRAFT_SCHEMA
from getaudits_copilot.model import json_reply, text_reply
from getaudits_copilot.routes.drafts import NO_DRAFT
from getaudits_copilot.sweep import sweep_tenant, tenants_with_work
from getaudits_copilot.sweeper_app import create_copilot_sweeper_app
from getaudits_shared.ids import new_id
from psycopg.types.json import Jsonb

from .conftest import NOW
from .test_chat import ai_on, ask, done, tool_use
from .test_drafts import GOOD

CONVERSATIONS = "/api/copilot/conversations"


@pytest.fixture
def script(model):
    model.requests.clear()
    model.replies.clear()
    yield model.replies
    model.replies.clear()


OTHER = "2" * 32


def started(events) -> str:
    assert events[0]["type"] == "start", events
    return events[0]["conversationId"]


def test_fr_010_12_a_person_lists_only_their_own_conversations(stack, script, db_rows):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    script += [text_reply("First answer."), text_reply("Second answer.")]
    first = started(ask(api, me, "Which actions are overdue?"))
    second = started(ask(api, me, "What are the most failed questions this quarter?"))
    script.append(text_reply("Theirs."))
    ask(api, api.as_user(tenant, user_id=OTHER, name="Grace Hopper"), "Someone else asks")

    db_rows(
        tenant,
        "UPDATE copilot.conversations SET updated_at = %s WHERE id = %s",
        (NOW - timedelta(days=1), first),
    )

    r = api.client.get(CONVERSATIONS, headers=me)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    # Last used first, named by the first question.
    assert [c["id"] for c in body["items"]] == [second, first]
    titles = {c["title"] for c in body["items"]}
    assert titles == {
        "Which actions are overdue?",
        "What are the most failed questions this quarter?",
    }

    page = api.client.get(CONVERSATIONS, params={"limit": 1, "offset": 1}, headers=me).json()
    assert page["total"] == 2 and len(page["items"]) == 1


def test_a_conversation_reads_back_in_order_with_figures_and_label(stack, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    analytics.answers["actions_summary"] = {"open": 3}
    script += [
        tool_use(
            "actions_summary",
            {"from": None, "to": None, "companyIds": [], "locationIds": [], "checklistIds": []},
        ),
        text_reply("There are 3 open actions."),
    ]
    cid = started(ask(api, me, "How many actions are open?"))
    script.append(text_reply("Nothing to add."))
    ask(api, me, "Anything else?", conversation=cid)

    r = api.client.get(f"{CONVERSATIONS}/{cid}", headers=me)
    assert r.status_code == 200, r.text
    messages = r.json()["messages"]
    assert [(m["role"], m["text"]) for m in messages] == [
        ("user", "How many actions are open?"),
        ("assistant", "Let me look. There are 3 open actions."),
        ("user", "Anything else?"),
        ("assistant", "Nothing to add."),
    ]
    answer, plain = messages[1], messages[3]
    assert answer["figures"][0]["link"] == "/analytics/insights/actions"
    assert answer["figuresNote"] is None and answer["label"].startswith("AI draft")
    assert plain["figures"] == [] and plain["figuresNote"] == "This answer used no figures."
    assert messages[0]["label"] is None and messages[0]["drafts"] == []

    other = api.as_user(tenant, user_id=OTHER)
    assert api.client.get(f"{CONVERSATIONS}/{cid}", headers=other).status_code == 404


def test_fr_010_12_deleting_a_conversation_removes_it_at_once(stack, script, db_rows):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    script.append(text_reply("An answer."))
    cid = started(ask(api, me, "A question to delete"))

    other = api.as_user(tenant, user_id=OTHER)
    assert api.client.delete(f"{CONVERSATIONS}/{cid}", headers=other).status_code == 404

    r = api.client.delete(f"{CONVERSATIONS}/{cid}", headers=me)
    assert r.status_code == 204, r.text
    assert db_rows(tenant, "SELECT id FROM copilot.conversations WHERE id = %s", (cid,)) == []
    assert (
        db_rows(tenant, "SELECT id FROM copilot.messages WHERE conversation_id = %s", (cid,)) == []
    )
    assert api.client.delete(f"{CONVERSATIONS}/{cid}", headers=me).status_code == 404
    assert api.client.get(f"{CONVERSATIONS}/{cid}", headers=me).status_code == 404
    assert api.client.delete(f"{CONVERSATIONS}/not-an-id", headers=me).status_code == 422


def test_conversations_need_copilot_access_but_not_ai_on(stack):
    api = stack["api"]
    tenant = new_id()
    r = api.client.get(CONVERSATIONS, headers=api.as_user(tenant))
    assert r.status_code == 200 and r.json() == {"items": [], "total": 0}
    r = api.client.get(CONVERSATIONS, headers=api.as_user(tenant, copilot=()))
    assert r.status_code == 403


def test_fr_010_13_a_checklist_request_gives_a_draft_card(stack, model, script, db_rows):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    script += [
        tool_use("draft_checklist", {"request": "A weekly fire safety walk for our office"}),
        json_reply(GOOD, tokens=(1200, 800)),
        text_reply("Your draft is ready to open."),
    ]
    events = ask(api, me, "Generate a fire safety inspection template")
    end = done(events)
    assert end["status"] == "answered"
    [card] = end["drafts"]
    assert card["name"] == "Weekly fire safety walk"
    assert (card["questionCount"], card["sectionCount"]) == (4, 2)
    assert len(card["content"]["pages"][0]["sections"][0]["questions"][0]["id"]) == 32
    assert {"type": "tool", "name": "draft_checklist"} in events

    # The chat offered the tool; the draft was asked for as Create with AI asks (T4).
    assert "draft_checklist" in [t["name"] for t in model.requests[0].tools]
    drafting = model.requests[1]
    assert drafting.schema == DRAFT_SCHEMA and drafting.effort == "medium"
    assert "weekly fire safety walk" in drafting.messages[0]["content"]
    # The model hears the card is ready, not its questions.
    result = model.requests[2].messages[-1]["content"][0]
    assert "Weekly fire safety walk" in result["content"] and "4 questions" in result["content"]

    # Kept with the answer, so the conversation shows the card again.
    cid = started(events)
    saved = api.client.get(f"{CONVERSATIONS}/{cid}", headers=me).json()["messages"][1]
    assert saved["drafts"] == [card]
    # Every call's tokens count: the chat calls and the draft.
    [usage] = db_rows(tenant, "SELECT input_tokens, output_tokens FROM copilot.ai_usage")
    assert usage["input_tokens"] >= 1200 and usage["output_tokens"] >= 800


def test_draft_card_needs_checklist_create_access(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    viewer = api.as_user(tenant, checklists=("view",))
    script += [
        tool_use("draft_checklist", {"request": "A weekly fire safety walk for our office"}),
        text_reply("Creating checklists needs access to the checklist library."),
    ]
    end = done(ask(api, viewer, "Generate a fire safety inspection template"))
    assert end["drafts"] == []
    assert "draft_checklist" not in [t["name"] for t in model.requests[0].tools]
    result = model.requests[1].messages[-1]["content"][0]
    assert result["is_error"] and "There is no tool" in result["content"]


def test_a_draft_that_fails_twice_is_said_plainly(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    bad = {**GOOD, "pages": []}
    script += [
        tool_use("draft_checklist", {"request": "A weekly fire safety walk for our office"}),
        json_reply(bad),
        json_reply(bad),
        text_reply("I could not create a draft."),
    ]
    end = done(ask(api, api.as_user(tenant), "Generate a fire safety inspection template"))
    assert end["drafts"] == []
    result = model.requests[3].messages[-1]["content"][0]
    assert result["is_error"] and result["content"] == NO_DRAFT


def test_one_draft_per_answer(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    script += [
        tool_use("draft_checklist", {"request": "A weekly fire safety walk for our office"}),
        json_reply(GOOD),
        tool_use("draft_checklist", {"request": "Another one for the warehouse please"}, uid="t2"),
        text_reply("Here is one draft."),
    ]
    end = done(ask(api, api.as_user(tenant), "Two templates please"))
    assert len(end["drafts"]) == 1
    result = model.requests[3].messages[-1]["content"][0]
    assert result["is_error"] and "one draft per answer" in result["content"]


async def _seed(cur, tenant, blobs):
    """An old and a recent conversation, an expired conversion with a file and one in time."""
    ids = {}
    for name, at in (("old", NOW - timedelta(days=91)), ("recent", NOW - timedelta(days=89))):
        ids[name] = new_id()
        await cur.execute(
            "INSERT INTO copilot.conversations (id, tenant_id, user_id, title, created_at,"
            " updated_at) VALUES (%s, %s, %s, 'q', %s, %s)",
            (ids[name], tenant, "1" * 32, at, at),
        )
        await cur.execute(
            "INSERT INTO copilot.messages (id, tenant_id, conversation_id, role, text,"
            " created_at) VALUES (%s, %s, %s, 'user', 'q', %s)",
            (new_id(), tenant, ids[name], at),
        )
    for name, created in (
        ("expired", NOW - timedelta(hours=25)),
        ("live", NOW - timedelta(hours=1)),
    ):
        ids[name] = new_id()
        key = f"uploads/{tenant}/{ids[name]}/0"
        blobs.write(key, b"%PDF-1.7 test")
        await cur.execute(
            "INSERT INTO copilot.conversions (id, tenant_id, user_id, files, status, created_at,"
            " expires_at) VALUES (%s, %s, %s, %s, 'waiting', %s, %s)",
            (
                ids[name],
                tenant,
                "1" * 32,
                Jsonb([{"key": key, "name": "a.pdf", "type": "application/pdf"}]),
                created,
                created + timedelta(hours=24),
            ),
        )
    return ids


def test_plan_a15_the_daily_sweep(stack, in_tenant, db_rows):
    blobs = stack["blobs"]
    tenant = new_id()
    ids = in_tenant(tenant, lambda cur: _seed(cur, tenant, blobs))

    assert tenant in in_tenant(tenant, lambda cur: tenants_with_work(cur, NOW))
    assert in_tenant(tenant, lambda cur: sweep_tenant(blobs, cur, NOW)) == 2

    left = {r["id"] for r in db_rows(tenant, "SELECT id FROM copilot.conversations")}
    assert left == {ids["recent"]}
    assert (
        db_rows(tenant, "SELECT id FROM copilot.messages WHERE conversation_id = %s", (ids["old"],))
        == []
    )
    rows = {
        r["id"]: r
        for r in db_rows(tenant, "SELECT id, status, files_deleted_at FROM copilot.conversions")
    }
    # The expired conversion's file is gone and marked; its record stays (article 4).
    assert rows[ids["expired"]]["files_deleted_at"] == NOW
    assert rows[ids["expired"]]["status"] == "waiting"
    assert blobs.read(f"uploads/{tenant}/{ids['expired']}/0") is None
    assert rows[ids["live"]]["files_deleted_at"] is None
    assert blobs.read(f"uploads/{tenant}/{ids['live']}/0") is not None

    # A second run finds nothing more for the tenant.
    assert tenant not in in_tenant(tenant, lambda cur: tenants_with_work(cur, NOW))
    assert in_tenant(tenant, lambda cur: sweep_tenant(blobs, cur, NOW)) == 0


def test_the_sweeper_function_runs(migrated_db, stack):
    import asyncio

    from fastapi.testclient import TestClient

    app = create_copilot_sweeper_app(
        stack["blobs"], database_url=migrated_db.app_url, clock=lambda: NOW
    )
    options = {"backend_options": {"loop_factory": asyncio.SelectorEventLoop}}
    with TestClient(app, **options) as client:
        assert client.get("/health").json() == {"status": "ok"}
        r = client.post("/events", json={})
        assert r.status_code == 200, r.text
        assert r.json()["failed"] == 0
