"""010 T3: allowance and per person limit at their edges, and the 80 percent warning
(FR-010-04; AC-010-07; plan A9). The stack's allowance is 10,000 tokens; NOW is 6 January 2027."""

from datetime import UTC, date, datetime

from getaudits_copilot import notice
from getaudits_copilot.usage import month_of, next_month
from getaudits_shared.ids import new_id

PROBE = "/api/copilot/test-probe"
CALL = "/api/copilot/test-probe-call"


def ai_on(api) -> str:
    tenant = new_id()
    r = api.client.put(
        "/api/copilot/ai-settings",
        json={"enabled": True, "noticeVersion": notice.VERSION},
        headers=api.as_user(tenant, ai_settings=("view", "edit")),
    )
    assert r.status_code == 200
    return tenant


def test_twenty_requests_a_minute_per_person(stack):
    api = stack["api"]
    tenant = ai_on(api)
    ada = api.as_user(tenant)
    for _ in range(20):
        assert api.client.post(PROBE, headers=ada).status_code == 200
    r = api.client.post(PROBE, headers=ada)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "ai_rate_limited"
    # Another person in the same organisation is not held up.
    grace = api.as_user(tenant, user_id="2" * 32, name="Grace Hopper")
    assert api.client.post(PROBE, headers=grace).status_code == 200


def test_tokens_add_up_and_the_allowance_stops_the_next_request(stack):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    assert api.client.post(CALL, params={"tokens": 6000}, headers=me).json() == {"used": 6000}
    # 9,999 used: one token left, so the next request is still allowed.
    assert api.client.post(CALL, params={"tokens": 3999}, headers=me).json() == {"used": 9999}
    # That call goes past the allowance; the one after it is refused.
    assert api.client.post(CALL, params={"tokens": 500}, headers=me).json() == {"used": 10499}
    r = api.client.post(PROBE, headers=me)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "ai_allowance_used"
    usage = api.client.get(
        "/api/copilot/ai-settings", headers=api.as_user(tenant, ai_settings=("view",))
    ).json()["usage"]
    assert (usage["used"], usage["remaining"]) == (10499, 0)


def test_eighty_percent_warns_the_administrator_once_a_month(stack, db_rows):
    api = stack["api"]
    tenant = ai_on(api)
    me = api.as_user(tenant)
    api.client.post(CALL, params={"tokens": 7999}, headers=me)
    assert db_rows(tenant, "SELECT 1 FROM copilot.outbox WHERE kind = 'ai.allowance_warning'") == []
    api.client.post(CALL, params={"tokens": 1}, headers=me)  # exactly 80 percent
    api.client.post(CALL, params={"tokens": 1000}, headers=me)
    [event] = db_rows(tenant, "SELECT data FROM copilot.outbox WHERE kind = 'ai.allowance_warning'")
    data = event["data"]["data"]
    assert data == {
        "used": 8000,
        "allowance": 10000,
        "percent": 80,
        "month": "2027-01-01",
        "resets_at": "2027-02-01T00:00:00+00:00",
        "administrator_id": "1" * 32,
    }
    [usage] = db_rows(tenant, "SELECT warned_at, requests FROM copilot.ai_usage")
    assert usage["warned_at"] is not None and usage["requests"] == 3


def test_month_arithmetic():
    assert month_of(datetime(2027, 1, 31, 23, 59, tzinfo=UTC)) == date(2027, 1, 1)
    assert next_month(date(2027, 12, 1)) == date(2028, 1, 1)
    assert next_month(date(2027, 1, 1)) == date(2027, 2, 1)
