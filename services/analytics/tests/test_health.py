"""Configuration health (009 T12; FR-009-17; plan A9).

Seeded gaps, as the owning services report them:

- locations: North and South are active; actions says South has no assignee rule;
- checklists: Kitchen (failing choices, department D1) and Bar (failing choices) and Lobby
  (no failing choice); actions says Bar has no configuration;
- schedules says Lobby is not scheduled and "Night round" has no assignees;
- platform says Zed has no role.
"""

from __future__ import annotations

import pytest

NORTH, SOUTH = "b" * 32, "d" * 32
KITCHEN, BAR, LOBBY = "1" * 32, "2" * 32, "3" * 32
ROUND, ZED, D1 = "4" * 32, "5" * 32, "6" * 32
FULL = ("analytics:portal:view", "analytics:portal:archive")
URL = "/api/analytics/configuration-health"


@pytest.fixture
def seeded(services, more_services):
    schedules, platform = services
    ACTIONS, FORMS = more_services  # noqa: N806  (the conftest names)

    def platform_answer(op, tenant_id, args):
        if op == "locations":
            assert args["status"] == "active"
            return {
                "locations": [{"id": NORTH, "name": "North"}, {"id": SOUTH, "name": "South"}],
                "next": None,
            }
        return {"users": [{"id": ZED, "name": "Zed"}]}

    def forms_answer(op, tenant_id, args):
        return {
            "checklists": [
                {"id": BAR, "name": "Bar", "departmentIds": [], "failingChoices": True},
                {"id": KITCHEN, "name": "Kitchen", "departmentIds": [D1], "failingChoices": True},
                {"id": LOBBY, "name": "Lobby", "departmentIds": [], "failingChoices": False},
            ]
        }

    def actions_answer(op, tenant_id, args):
        if op == "assignee_gaps":
            assert sorted(args["location_ids"]) == [NORTH, SOUTH]
            return {"locationIds": [SOUTH]}
        assert [c["id"] for c in args["checklists"]] == [BAR, KITCHEN]
        return {"checklistIds": [BAR]}

    def schedules_answer(op, tenant_id, args):
        if op == "unscheduled":
            assert args["checklist_ids"] == [BAR, KITCHEN, LOBBY]
            return {"checklistIds": [LOBBY]}
        return {"schedules": [{"id": ROUND, "title": "Night round"}]}

    platform.answer = platform_answer
    FORMS.answer = forms_answer
    ACTIONS.answer = actions_answer
    schedules.answer = schedules_answer
    return schedules, platform, ACTIONS, FORMS


def _by_key(body):
    return {c["key"]: c for c in body["checks"]}


def test_never_run_reads_not_run(api, tenant):
    response = api.client.get(URL, headers=api.as_user(tenant, FULL))
    assert response.status_code == 200
    body = response.json()
    assert body["ranAt"] is None
    assert [c["status"] for c in body["checks"]] == ["not_run"] * 5


def test_each_check_finds_its_seeded_gap_and_links_to_the_fix(api, tenant, seeded, db_rows):
    response = api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL))
    assert response.status_code == 200, response.text
    checks = _by_key(response.json())
    expected = {
        "locations_without_assignee": (SOUTH, "South", "/actions/assignees"),
        "checklists_without_configuration": (BAR, "Bar", "/actions/settings"),
        "checklists_not_scheduled": (LOBBY, "Lobby", "/schedules/new"),
        "schedules_without_assignees": (ROUND, "Night round", f"/schedules/{ROUND}/edit"),
        "users_without_role": (ZED, "Zed", "/configuration/users"),
    }
    for key, (gap_id, name, fix) in expected.items():
        check = checks[key]
        assert check["status"] == "attention", key
        assert check["found"] == 1
        assert check["items"] == [{"id": gap_id, "name": name, "fixPath": fix}]
        assert check["ranBy"] == "Ada Lovelace"
        assert check["ranAt"] is not None
    # Published checklists are read once per run, shared by two checks.
    forms = seeded[3]
    assert [op for op, _ in forms.calls] == ["published_checklists"]

    stored = api.client.get(URL, headers=api.as_user(tenant, FULL)).json()
    assert _by_key(stored) == checks

    log = db_rows(tenant, "SELECT action, entity_type, after FROM analytics.activity_log")
    assert len(log) == 1
    assert log[0]["action"] == "run"
    assert log[0]["entity_type"] == "configuration_health"
    assert log[0]["after"]["users_without_role"] == {"status": "attention", "found": 1}


def test_a_clean_tenant_reads_ok(api, tenant, seeded):
    schedules, platform, actions, _ = seeded
    actions.answer = lambda op, t, a: {"locationIds": [], "checklistIds": []}
    schedules.answer = lambda op, t, a: {"checklistIds": [], "schedules": []}
    platform_answer = platform.answer
    platform.answer = lambda op, t, a: (
        {"users": []} if op == "users_without_role" else platform_answer(op, t, a)
    )
    body = api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL)).json()
    assert {c["status"] for c in body["checks"]} == {"ok"}
    assert all(c["items"] == [] and c["found"] == 0 for c in body["checks"])


def test_an_unreachable_service_marks_only_its_checks(api, tenant, seeded):
    schedules = seeded[0]
    schedules.down = True
    checks = _by_key(api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL)).json())
    for key in ("checklists_not_scheduled", "schedules_without_assignees"):
        assert checks[key]["status"] == "unavailable"
        assert checks[key]["message"] == "The schedules service cannot be reached."
        assert checks[key]["items"] == []
    assert checks["locations_without_assignee"]["status"] == "attention"
    assert checks["users_without_role"]["status"] == "attention"


def test_a_rerun_replaces_the_last_result(api, tenant, seeded):
    api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL))
    seeded[1].answer = lambda op, t, a: (
        {"users": []}
        if op == "users_without_role"
        else {"locations": [{"id": NORTH, "name": "North"}], "next": None}
    )
    seeded[2].answer = lambda op, t, a: {"locationIds": [], "checklistIds": [BAR]}
    checks = _by_key(api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL)).json())
    assert checks["users_without_role"]["status"] == "ok"
    assert checks["locations_without_assignee"]["found"] == 0


def test_only_fifty_gaps_are_kept_but_all_are_counted(api, tenant, seeded):
    users = [{"id": f"{i:032x}", "name": f"User {i:03d}"} for i in range(1, 61)]
    platform_answer = seeded[1].answer
    seeded[1].answer = lambda op, t, a: (
        {"users": users} if op == "users_without_role" else platform_answer(op, t, a)
    )
    check = _by_key(api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL)).json())[
        "users_without_role"
    ]
    assert check["found"] == 60
    assert len(check["items"]) == 50


def test_full_access_is_needed(api, tenant, seeded):
    viewer = api.as_user(tenant)
    assert api.client.get(URL, headers=viewer).status_code == 403
    assert api.client.post(f"{URL}/run", headers=viewer).status_code == 403


def test_results_stay_inside_their_tenant(api, tenant, seeded):
    import uuid

    api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL))
    other = uuid.uuid4().hex
    body = api.client.get(URL, headers=api.as_user(other, FULL)).json()
    assert [c["status"] for c in body["checks"]] == ["not_run"] * 5


def test_large_tenants_are_read_in_pages_and_asked_in_chunks(api, tenant, seeded):
    """CodeAnt on #412: 6,000 locations come in two pages and go to actions in two chunks."""
    _, platform, actions, _ = seeded
    ids = [f"{i:032x}" for i in range(1, 6001)]

    def platform_answer(op, t, args):
        if op == "users_without_role":
            return {"users": []}
        start = ids.index(args["after"]) + 1 if args.get("after") else 0
        page = ids[start : start + args["limit"]]
        more = start + args["limit"] < len(ids)
        return {
            "locations": [{"id": i, "name": f"Site {i[-4:]}"} for i in page],
            "next": page[-1] if more else None,
        }

    platform.answer = platform_answer
    actions.answer = lambda op, t, a: {
        "locationIds": a.get("location_ids", [])[:1],
        "checklistIds": [],
    }
    checks = _by_key(api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL)).json())
    sizes = [len(a["location_ids"]) for op, a in actions.calls if op == "assignee_gaps"]
    assert sizes == [5000, 1000]
    assert [a.get("after") for op, a in platform.calls if op == "locations"] == [None, ids[4999]]
    assert checks["locations_without_assignee"]["found"] == 2


def test_a_check_that_cannot_read_everything_says_so(api, tenant, seeded):
    """A check never reports on part of the data: past its page limit it could not run."""
    forms = seeded[3]
    forms.answer = lambda op, t, a: {"checklists": [], "next": "f" * 32}
    checks = _by_key(api.client.post(f"{URL}/run", headers=api.as_user(tenant, FULL)).json())
    for key in ("checklists_without_configuration", "checklists_not_scheduled"):
        assert checks[key]["status"] == "unavailable"
        assert checks[key]["message"] == "There are too many records in forms to check at once."
    assert checks["users_without_role"]["status"] == "attention"
