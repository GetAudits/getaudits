"""010 T4: Create with AI (FR-010-05, 06, 16, 17; AC-010-02, 06; plan A4, A5).

Every test uses the scripted model client: no test calls a real model.
"""

import copy

import pytest
from getaudits_copilot import notice
from getaudits_copilot.drafts import DRAFT_SCHEMA, DraftError, to_content
from getaudits_copilot.model import ModelReply, json_reply, text_reply
from getaudits_shared.checklist import validate_for_publish
from getaudits_shared.ids import new_id

DRAFTS = "/api/copilot/drafts"
ASK = {
    "description": "A weekly fire safety walk for a small office, 15 questions",
    "industry": "retail",
    "scoring": "pass_fail",
    "questions": 15,
}


def answer(label: str, score, *, failed=False, na=False, colour="green") -> dict:
    return {"label": label, "colour": colour, "score": score, "failed": failed, "na": na}


PASS_FAIL = [
    answer("Pass", 100),
    answer("Fail", 0, failed=True, colour="red"),
    answer("N/A", None, na=True, colour="grey"),
]


def check(text: str) -> dict:
    return {
        "type": "single-choice",
        "text": text,
        "help": "",
        "required": True,
        "options": copy.deepcopy(PASS_FAIL),
        "unit": "",
    }


GOOD = {
    "name": "Weekly fire safety walk",
    "description": "A short walk round the office to check fire safety.",
    "scoring": True,
    "pages": [
        {
            "title": "Walk round",
            "sections": [
                {
                    "title": "Exits",
                    "questions": [
                        check("Are fire exits clear?"),
                        check("Are exit signs lit?"),
                        {
                            "type": "number",
                            "text": "How many extinguishers are on this floor?",
                            "help": "",
                            "required": False,
                            "options": [],
                            "unit": "units",
                        },
                    ],
                },
                {"title": "Alarms", "questions": [check("Was the alarm tested this week?")]},
            ],
        }
    ],
}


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


def used(stack, tenant) -> int:
    api = stack["api"]
    return api.client.get(
        "/api/copilot/ai-settings", headers=api.as_user(tenant, ai_settings=("view",))
    ).json()["usage"]["used"]


def test_ac_010_02_a_draft_that_passes_the_content_checks(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(json_reply(GOOD, tokens=(1200, 800)))
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "Weekly fire safety walk"
    assert (body["questionCount"], body["sectionCount"]) == (4, 2)
    assert body["label"] == "AI draft. Check it before you rely on it."
    content = body["content"]
    # New ids from the service; failed answers ask for a comment (FR-010-06).
    question = content["pages"][0]["sections"][0]["questions"][0]
    assert len(question["id"]) == 32
    fail = next(o for o in question["options"] if o["label"] == "Fail")
    assert fail["failed"] and fail["requireComment"]
    from getaudits_shared.checklist import Content

    assert validate_for_publish(Content.model_validate(content)) == []
    # What was asked, how: structured output, medium effort, the request in the user turn.
    [sent] = model.requests
    assert sent.schema == DRAFT_SCHEMA and sent.effort == "medium"
    assert "fire safety walk" in sent.messages[0]["content"]
    assert "Industry: Retail." in sent.messages[0]["content"]
    assert "fire safety" not in sent.system  # the system prompt is fixed text (plan A7)
    assert used(stack, tenant) == 2000


def test_ac_010_06_claim_words_are_asked_again_once_then_refused(stack, model, script):
    api = stack["api"]
    tenant = ai_on(api)
    claim = copy.deepcopy(GOOD)
    claim["name"] = "Certified fire safety walk"
    claim["pages"][0]["sections"][0]["questions"][0]["text"] = "Is the office compliant?"
    script += [json_reply(claim), json_reply(claim)]
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))
    assert r.status_code == 422
    assert r.json()["error"] == {
        "code": "ai_draft_refused",
        "message": "Could not create a draft. Try rewording your request.",
        "details": None,
        "requestId": r.json()["error"]["requestId"],
    }
    _first, second = model.requests
    # The retry carries the problems; both calls are counted.
    retry = second.messages[-1]["content"]
    assert "compliant" in retry.lower() and "certified" in retry.lower()
    assert len(second.messages) == 3
    assert used(stack, tenant) == 300


def test_a_fixed_retry_is_used(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    broken = copy.deepcopy(GOOD)
    broken["pages"][0]["sections"][0]["questions"][0]["options"] = [PASS_FAIL[0]]
    script += [json_reply(broken), json_reply(GOOD)]
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))
    assert r.status_code == 200
    assert r.json()["questionCount"] == 4


def test_fr_010_17_a_declined_request_is_said_plainly_and_counted(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(ModelReply([], "refusal", 40, 0))
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))
    assert r.status_code == 422
    error = r.json()["error"]
    assert (error["code"], error["message"]) == (
        "ai_refused",
        "Copilot could not help with that request.",
    )
    assert used(stack, tenant) == 40


def test_a_cut_off_or_unreadable_answer_is_retried(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    script += [ModelReply([{"type": "text", "text": "{"}], "max_tokens", 10, 10)]
    script += [text_reply("not json")]
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_draft_refused"


def test_drafts_need_ai_on_and_checklist_create_access(stack, script):
    api = stack["api"]
    off = new_id()
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(off))
    assert r.status_code == 403 and r.json()["error"]["code"] == "ai_disabled"
    tenant = ai_on(api)
    reader = api.as_user(tenant, checklists=("view",))
    assert api.client.post(DRAFTS, json=ASK, headers=reader).status_code == 403
    assert script == []  # no model call was made


@pytest.mark.parametrize(
    "change",
    [
        {"description": "too short"},
        {"description": "x" * 2001},
        {"questions": 9},
        {"questions": 61},
        {"scoring": "points"},
        {"industry": "space"},
    ],
)
def test_the_request_is_checked(stack, change):
    api = stack["api"]
    tenant = ai_on(api)
    r = api.client.post(DRAFTS, json={**ASK, **change}, headers=api.as_user(tenant))
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_unavailable_model_answers_503(stack, script):
    api = stack["api"]
    tenant = ai_on(api)
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))  # nothing scripted
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_unavailable"


def test_an_unreachable_retry_keeps_the_first_calls_tokens(stack, model, script):
    """CodeAnt on #429: the first call's tokens were rolled back with the 503."""
    api = stack["api"]
    tenant = ai_on(api)
    script.append(json_reply({**GOOD, "name": ""}, tokens=(900, 100)))  # needs a retry
    r = api.client.post(DRAFTS, json=ASK, headers=api.as_user(tenant))  # no second reply
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_unavailable"
    assert used(stack, tenant) == 1000
    # Each request kept the messages it was sent with (the retry adds to a new list).
    first, second = model.requests
    assert len(first.messages) == 1 and len(second.messages) == 3


def test_to_content_rules():
    draft = to_content(copy.deepcopy(GOOD))
    assert draft.question_count == 4
    with pytest.raises(DraftError) as exc:
        to_content({**GOOD, "name": ""})
    assert "the draft needs a name" in exc.value.problems
    with pytest.raises(DraftError) as exc:
        to_content({**GOOD, "description": "Walk round \u2014 quickly"})
    assert any("em dash" in p for p in exc.value.problems)
    with pytest.raises(DraftError):
        to_content({**GOOD, "pages": "nope"})
    with pytest.raises(DraftError) as exc:
        to_content({**GOOD, "pages": []})
    assert any(p.startswith("no_questions") for p in exc.value.problems)
