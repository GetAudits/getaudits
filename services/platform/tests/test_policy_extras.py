"""Extra capabilities on permission set rows (feature 004 T1; FR-004-27, 28; AC-004-10; plan A5)."""

import pytest
from getaudits_shared.ids import new_id

BASE = "/api/platform/policies"


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _create(api, world, tier: str, levels: dict, extras: dict):
    body = {"name": f"Set {new_id()[:8]}", "licenceType": tier, "levels": levels, "extras": extras}
    return api.client.post(BASE, json=body, headers=api.as_user(world["a"], "admin"))


def test_lite_set_with_skip_and_others_is_saved_and_returned(api, world):
    res = _create(
        api, world, "LITE", {"feat:schedules": "read"}, {"feat:schedules": ["skip", "others"]}
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["levels"]["feat:schedules"] == "read"
    assert body["extras"] == {"feat:schedules": ["others", "skip"]}
    again = api.client.get(f"{BASE}/{body['id']}", headers=api.as_user(world["a"], "admin"))
    assert again.json()["extras"] == {"feat:schedules": ["others", "skip"]}


def test_lock_is_above_a_lite_licence(api, world):
    res = _create(api, world, "LITE", {"feat:schedules": "read"}, {"feat:schedules": ["lock"]})
    assert res.status_code == 422, res.text
    assert res.json()["error"]["details"]["violations"] == [
        {"feature": "feat:schedules", "action": "schedule:portal:lock", "reason": "above_licence"}
    ]


def test_an_extra_needs_the_row_and_must_exist(api, world):
    off = _create(api, world, "FULL", {}, {"feat:schedules": ["skip"]})
    assert off.status_code == 422
    assert off.json()["error"]["details"]["violations"][0]["reason"] == "extra_without_row"
    unknown = _create(api, world, "FULL", {"feat:schedules": "full"}, {"feat:schedules": ["fly"]})
    assert unknown.status_code == 422
    assert unknown.json()["error"]["details"]["violations"][0]["reason"] == "unknown_action"


def test_sets_without_extras_return_an_empty_map(api, world):
    res = _create(api, world, "FULL", {"feat:locations": "read"}, {})
    assert res.status_code == 201, res.text
    assert res.json()["extras"] == {}
