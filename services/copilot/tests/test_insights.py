"""010 T12: AI insights on the management view (FR-010-02, 03, 15, 16, 17; plan A4, A14).

The model is scripted and analytics is a fake internal function: no test calls a real model.
"""

import json
from datetime import timedelta

import pytest
from getaudits_copilot import notice
from getaudits_copilot.model import ModelReply, json_reply
from getaudits_copilot.routes.insights import NO_FIGURES, NO_INSIGHTS, REFRESHES, SCHEMA
from getaudits_copilot.sweep import sweep_tenant
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalRefusal

from .conftest import NOW

INSIGHTS = "/api/copilot/insights"
NORTH, SOUTH = "b" * 32, "d" * 32
FILTERS = {"from": "2026-12-08", "to": "2027-01-06"}
RESULTS = {
    "items": [
        {"id": NORTH, "name": "North", "averageScore": 62.0, "completed": 4},
        {"id": SOUTH, "name": "South", "averageScore": 88.0, "completed": 5},
    ],
    "total": {"completed": 9, "averageScore": 76.4},
}
FAILED = {"items": [{"question": "Fire exits clear", "answered": 9, "failed": 4}]}
ACTIONS = {"open": 7, "overdue": 3, "topLocations": [{"name": "North", "open": 5}]}
SCHEDULES = {"planned": 10, "onTime": 6, "late": 2, "missed": 2}
GOOD = {
    "observations": [
        {
            "text": "North has the lowest average score of the two locations.",
            "figures": "North 62%, South 88%",
            "source": "audit_results",
        },
        {
            "text": "Fire exits clear fails almost half the time.",
            "figures": "4 failed of 9 answered",
            "source": "failed_questions",
        },
        {
            "text": "Three corrective actions are overdue, most of the open ones at North.",
            "figures": "7 open, 3 overdue, 5 open at North",
            "source": "actions_summary",
        },
    ]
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


@pytest.fixture
def figures(analytics):
    analytics.answers.update(
        {
            "audit_results": RESULTS,
            "failed_questions": FAILED,
            "actions_summary": ACTIONS,
            "schedule_completion": SCHEDULES,
        }
    )
    return analytics


def post(api, headers, refresh=False, **filters):
    return api.client.post(
        INSIGHTS, json={**FILTERS, **filters, "refresh": refresh}, headers=headers
    )


def test_fr_010_15_insights_with_figures_and_links(stack, model, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(json_reply(GOOD))
    r = post(api, api.as_user(tenant), locationIds=[NORTH, SOUTH, NORTH])
    assert r.status_code == 200, r.text
    body = r.json()
    insight = body["insight"]
    assert body["refreshesLeft"] == REFRESHES and body["note"] is None
    assert insight["day"] == "2027-01-06"
    assert insight["label"] == "AI draft. Check it before you rely on it."
    assert [o["figures"] for o in insight["observations"]] == [
        "North 62%, South 88%",
        "4 failed of 9 answered",
        "7 open, 3 overdue, 5 open at North",
    ]
    first = insight["observations"][0]
    assert first["label"] == "Audit results by location, 2026-12-08 to 2027-01-06"
    assert first["link"] == (
        "/analytics/summary?groupBy=location&from=2026-12-08&to=2027-01-06"
        f"&location={NORTH}&location={SOUTH}"
    )
    assert insight["observations"][2]["link"].startswith("/analytics/insights/actions?")

    # One structured call, low effort, with every source's figures (plan A4, A14).
    [request] = model.requests
    assert request.schema == SCHEMA
    assert (request.effort, request.max_tokens) == ("low", 4_000)
    asked = request.messages[0]["content"]
    assert "Today is 2027-01-06. The period is 2026-12-08 to 2027-01-06." in asked
    for source in ("audit_results", "failed_questions", "actions_summary", "schedule_completion"):
        assert f"Source {source}:" in asked
    # Every read used the person's own grant and the page's filters.
    reads = [(op, args) for op, _, args in figures.calls if op != "people_names"]
    assert [op for op, _ in reads] == [
        "audit_results",
        "failed_questions",
        "actions_summary",
        "schedule_completion",
    ]
    for _, args in reads:
        assert args["grant"].count(".") == 2
        assert args["query"]["location"] == [NORTH, SOUTH]


def test_fr_010_15_kept_for_the_day_so_opening_again_costs_nothing(stack, model, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    headers = api.as_user(tenant)
    script.append(json_reply(GOOD))
    first = post(api, headers).json()["insight"]

    # The same filters in another order, again and through GET: no model call.
    again = post(api, headers, companyIds=[]).json()["insight"]
    query = {**FILTERS}
    shown = api.client.get(INSIGHTS, params=query, headers=headers).json()
    assert again == first and shown["insight"] == first
    assert len(model.requests) == 1

    # Other filters have none yet; GET never asks the model.
    other = api.client.get(INSIGHTS, params={**query, "location": NORTH}, headers=headers).json()
    assert other["insight"] is None and len(model.requests) == 1


def test_insights_are_each_persons_own(stack, script, figures):
    """The figures follow each person's access, so one person's insights are never another's."""
    api = stack["api"]
    tenant = ai_on(api)
    script.append(json_reply(GOOD))
    assert post(api, api.as_user(tenant)).status_code == 200
    other = api.as_user(tenant, user_id="2" * 32, name="Alan Turing")
    assert api.client.get(INSIGHTS, params=FILTERS, headers=other).json()["insight"] is None


def test_plan_a14_refresh_replaces_and_is_limited_per_day(stack, model, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    headers = api.as_user(tenant)
    script.append(json_reply(GOOD))
    assert post(api, headers).json()["refreshesLeft"] == REFRESHES
    for left in range(REFRESHES - 1, -1, -1):
        changed = {"observations": GOOD["observations"][:1]}
        script.append(json_reply(changed))
        r = post(api, headers, refresh=True)
        assert r.status_code == 200, r.text
        assert r.json()["refreshesLeft"] == left
        assert len(r.json()["insight"]["observations"]) == 1
    # The tenant's refreshes are used up, for everyone in it; today's insights stay.
    other = api.as_user(tenant, user_id="2" * 32, name="Alan Turing")
    script.append(json_reply(GOOD))
    assert post(api, other).status_code == 200
    for who in (headers, other):
        r = post(api, who, refresh=True)
        assert r.status_code == 429
        assert r.json()["error"]["code"] == "ai_insights_refresh_limit"
    kept = api.client.get(INSIGHTS, params=FILTERS, headers=headers).json()
    assert kept["refreshesLeft"] == 0 and len(kept["insight"]["observations"]) == 1
    # A Refresh with nothing kept yet is a first look, not a refresh.
    script.append(json_reply(GOOD))
    r = post(api, headers, refresh=True, locationIds=[SOUTH])
    assert r.status_code == 200 and r.json()["insight"] is not None


def test_fr_010_03_names_never_reach_the_model_but_show_on_the_page(stack, model, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    figures.answers["people_names"] = ["Grace Hopper"]
    figures.answers["actions_summary"] = {"overdueByAssignee": [{"name": "Grace Hopper", "n": 3}]}
    script.append(
        json_reply(
            {
                "observations": [
                    {
                        "text": "Person 2 has the most overdue actions.",
                        "figures": "3 overdue for Person 2",
                        "source": "actions_summary",
                    }
                ]
            }
        )
    )
    r = post(api, api.as_user(tenant))
    assert r.status_code == 200, r.text
    [request] = model.requests
    assert "Grace Hopper" not in json.dumps(request.messages)
    [observation] = r.json()["insight"]["observations"]
    assert observation["text"] == "Grace Hopper has the most overdue actions."


def test_fr_010_16_a_claim_word_is_sent_back_once_then_refused(stack, model, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    claim = {
        "observations": [
            {"text": "North is compliant.", "figures": "North 62%", "source": "audit_results"}
        ]
    }
    script += [json_reply(claim), json_reply(GOOD)]
    assert post(api, api.as_user(tenant)).status_code == 200
    assert len(model.requests) == 2
    assert "cannot be used" in model.requests[1].messages[-1]["content"]

    model.requests.clear()
    script += [json_reply(claim), json_reply(claim)]
    r = post(api, api.as_user(tenant), locationIds=[NORTH])
    assert r.status_code == 422
    assert r.json()["error"] == {
        **r.json()["error"],
        "code": "ai_draft_refused",
        "message": NO_INSIGHTS,
    }
    # Nothing is kept for those filters.
    query = {**FILTERS, "location": NORTH}
    assert (
        api.client.get(INSIGHTS, params=query, headers=api.as_user(tenant)).json()["insight"]
        is None
    )


def test_an_observation_must_rest_on_figures_that_were_read(stack, model, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    figures.answers["schedule_completion"] = InternalRefusal("forbidden", "Not allowed")
    guessed = {
        "observations": [
            {
                "text": "Two audits were missed.",
                "figures": "2 missed",
                "source": "schedule_completion",
            }
        ]
    }
    script += [json_reply(guessed), json_reply(GOOD)]
    r = post(api, api.as_user(tenant))
    assert r.status_code == 200
    # The source the person cannot read was never sent, and the guess was sent back.
    assert "Source schedule_completion" not in model.requests[0].messages[0]["content"]
    assert "not given (schedule_completion)" in model.requests[1].messages[-1]["content"]


def test_no_figures_means_no_model_call(stack, model, script, analytics):
    api = stack["api"]
    tenant = ai_on(api)
    r = post(api, api.as_user(tenant))
    assert r.status_code == 200
    assert r.json() == {"insight": None, "refreshesLeft": REFRESHES, "note": NO_FIGURES}
    assert model.requests == []


def test_fr_010_17_a_declined_request_is_said_plainly(stack, script, figures):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(ModelReply([], "refusal", 10, 0))
    r = post(api, api.as_user(tenant))
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_refused"


def test_fr_010_02_insights_need_ai_on_and_copilot_access(stack, script, figures):
    api = stack["api"]
    off = new_id()
    for r in (
        post(api, api.as_user(off)),
        api.client.get(INSIGHTS, params=FILTERS, headers=api.as_user(off)),
    ):
        assert r.status_code == 403 and r.json()["error"]["code"] == "ai_disabled"
    tenant = ai_on(api)
    r = post(api, api.as_user(tenant, copilot=()))
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize(
    "filters",
    [
        {"from": "2027-01-06", "to": "2027-01-01"},
        {"from": "2025-01-01", "to": "2027-01-06"},
        {"locationIds": ["not-an-id"]},
        {"locationIds": [new_id() for _ in range(51)]},
    ],
)
def test_filters_are_checked(stack, figures, filters):
    api = stack["api"]
    tenant = ai_on(api)
    r = post(api, api.as_user(tenant), **filters)
    assert r.status_code == 422


def test_get_checks_the_period(stack):
    api = stack["api"]
    tenant = ai_on(api)
    r = api.client.get(
        INSIGHTS, params={"from": "2027-01-06", "to": "2027-01-01"}, headers=api.as_user(tenant)
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_filters"


def test_plan_a14_the_daily_sweep_removes_earlier_days(stack, script, figures, in_tenant, db_rows):
    api = stack["api"]
    tenant = ai_on(api)
    script.append(json_reply(GOOD))
    assert post(api, api.as_user(tenant)).status_code == 200
    db_rows(tenant, "UPDATE copilot.insights SET day = day - 1")
    db_rows(
        tenant,
        "INSERT INTO copilot.insight_refreshes (tenant_id, day, count) VALUES (%s, %s, 2)",
        (tenant, (NOW - timedelta(days=1)).date()),
    )
    assert in_tenant(tenant, lambda cur: sweep_tenant(None, cur, NOW)) == 1
    assert db_rows(tenant, "SELECT id FROM copilot.insights") == []
    assert db_rows(tenant, "SELECT day FROM copilot.insight_refreshes") == []
