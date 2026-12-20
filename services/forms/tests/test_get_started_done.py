"""Feature 008 T4 (FR-008-04; plan A7): forms tells the platform when get started is done.

The first checklist a tenant publishes, or any use of a library template, calls the platform's
internal `get_started_done` operation after the change is saved. A platform that cannot be
reached never stops the publish or the copy.
"""

import uuid

import pytest
from getaudits_forms.app import API_PREFIX
from getaudits_shared.internal import InternalCallError

TEMPLATE = "warehouse-racking-inspection"
URL = f"{API_PREFIX}/checklists"


def hexid() -> str:
    return uuid.uuid4().hex


def ready(api, tenant, name="Kitchen hygiene") -> tuple[str, dict]:
    """A checklist whose draft holds one Yes / No / N/A question."""
    headers = api.as_user(tenant)
    cid = api.client.post(URL, json={"name": name}, headers=headers).json()["id"]
    d = api.client.get(f"{URL}/{cid}/draft", headers=headers).json()
    d["content"]["pages"][0]["sections"][0]["questions"] = [
        {
            "id": hexid(),
            "type": "single-choice",
            "text": "Is the floor clean?",
            "options": [
                {"id": hexid(), "label": "Yes", "colour": "green", "score": 1},
                {"id": hexid(), "label": "No", "colour": "red", "score": 0, "failed": True},
                {"id": hexid(), "label": "N/A", "na": True},
            ],
        }
    ]
    r = api.client.put(
        f"{URL}/{cid}/draft",
        json={"revision": d["revision"], "content": d["content"]},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return cid, r.json()


def publish(api, tenant, cid):
    return api.client.post(f"{URL}/{cid}/publish", json={}, headers=api.as_user(tenant))


class Recorder:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list = []
        self.fail = fail

    async def call(self, op, tenant_id, **args):
        self.calls.append((op, tenant_id, args))
        if self.fail:
            raise InternalCallError("down")
        return {"done": True, "changed": True}


@pytest.fixture
def platform(api):
    recorder = Recorder()
    api.client.app.state.platform = recorder
    yield recorder
    api.client.app.state.platform = None


def user_of(api, tenant) -> str:
    return api.client.get(f"{API_PREFIX}/me", headers=api.as_user(tenant)).json()["userId"]


def test_the_first_publish_marks_get_started_done_and_later_ones_do_not(api, tenant, platform):
    first, _ = ready(api, tenant, "Kitchen hygiene")
    assert publish(api, tenant, first).status_code == 200
    assert platform.calls == [("get_started_done", tenant, {"user_id": user_of(api, tenant)})]
    second, _ = ready(api, tenant, "Front of house")
    assert publish(api, tenant, second).status_code == 200
    assert len(platform.calls) == 1


def test_using_a_template_marks_get_started_done(api, tenant, platform):
    r = api.client.post(
        f"{API_PREFIX}/library/templates/{TEMPLATE}/use",
        json={"name": "Racking", "tagIds": [], "departmentIds": []},
        headers=api.as_user(tenant),
    )
    assert r.status_code == 201, r.text
    assert [c[0] for c in platform.calls] == ["get_started_done"]


def test_a_platform_that_cannot_be_reached_never_stops_the_publish(api, tenant):
    api.client.app.state.platform = Recorder(fail=True)
    try:
        cid, _ = ready(api, tenant)
        assert publish(api, tenant, cid).status_code == 200
    finally:
        api.client.app.state.platform = None


def test_a_bulk_publish_that_is_the_first_marks_it_once(api, tenant, platform):
    one, _ = ready(api, tenant, "One")
    two, _ = ready(api, tenant, "Two")
    r = api.client.post(
        f"{URL}/bulk", json={"action": "publish", "ids": [one, two]}, headers=api.as_user(tenant)
    )
    assert r.status_code == 200, r.text
    assert all(x["ok"] for x in r.json()["results"])
    assert [c[0] for c in platform.calls] == ["get_started_done"]
