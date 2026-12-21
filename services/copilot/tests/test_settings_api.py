"""010 T2: AI settings, the notice and the switch (FR-010-01, 02, 04; AC-010-01, 07)."""

from datetime import date

from getaudits_copilot import notice
from getaudits_shared.ids import new_id

SETTINGS = "/api/copilot/ai-settings"
STATUS = "/api/copilot/ai-status"
PROBE = "/api/copilot/test-probe"  # added by conftest: the checks of every model route


def admin(api, tenant):
    return api.as_user(tenant, ai_settings=("view", "create", "edit", "archive"))


def turn_on(api, tenant):
    r = api.client.put(
        SETTINGS,
        json={"enabled": True, "noticeVersion": notice.VERSION},
        headers=admin(api, tenant),
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_ac_010_01_off_by_default_then_on_after_the_notice(stack, db_rows):
    api = stack["api"]
    tenant = new_id()
    author = api.as_user(tenant)
    # A new tenant: AI is off, and every model route answers 403 ai_disabled.
    assert api.client.get(STATUS, headers=author).json() == {"enabled": False}
    r = api.client.post(PROBE, headers=author)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "ai_disabled"
    # The administrator reads the notice, then accepts it.
    body = api.client.get(SETTINGS, headers=admin(api, tenant)).json()
    assert body["enabled"] is False
    assert body["noticeVersion"] == notice.VERSION
    assert body["provider"] == "Amazon Bedrock (models by Anthropic)"
    assert body["region"] == "zz-model-1"  # the stack's placeholder AI region
    assert any("AWS region zz-model-1" in p for p in body["notice"])
    assert any("doesn't share your content with model providers" in p for p in body["notice"])
    # No claim the AWS pages do not make (spec Q9).
    assert not any("train" in p for p in body["notice"])
    on = turn_on(api, tenant)
    assert on["enabled"] is True
    assert on["acceptedVersion"] == notice.VERSION
    assert on["acceptedBy"] == "1" * 32
    assert api.client.get(STATUS, headers=author).json() == {"enabled": True}
    assert api.client.post(PROBE, headers=author).status_code == 200
    # The acceptance is in the activity log with user and time, and feeds the audit trail.
    [log] = db_rows(tenant, "SELECT * FROM copilot.activity_log")
    assert (log["action"], log["entity_type"], log["user_id"]) == ("update", "ai_setting", "1" * 32)
    assert log["after"]["noticeVersion"] == notice.VERSION
    assert log["after"]["acceptedAt"]
    kinds = sorted(r["kind"] for r in db_rows(tenant, "SELECT kind FROM copilot.outbox"))
    assert kinds == ["activity.recorded", "ai.setting_changed"]


def test_turning_on_needs_the_current_notice(stack):
    api = stack["api"]
    tenant = new_id()
    for version in (None, "0"):
        r = api.client.put(
            SETTINGS, json={"enabled": True, "noticeVersion": version}, headers=admin(api, tenant)
        )
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "notice_not_accepted"


def test_turning_off_stops_ai_at_once_and_is_logged(stack, db_rows):
    api = stack["api"]
    tenant = new_id()
    turn_on(api, tenant)
    r = api.client.put(SETTINGS, json={"enabled": False}, headers=admin(api, tenant))
    assert r.status_code == 200
    # The acceptance stays on record; AI is off.
    assert r.json()["enabled"] is False
    assert r.json()["acceptedVersion"] == notice.VERSION
    assert api.client.post(PROBE, headers=api.as_user(tenant)).status_code == 403
    logs = db_rows(tenant, "SELECT before, after FROM copilot.activity_log ORDER BY at, id")
    assert {(x["before"]["enabled"], x["after"]["enabled"]) for x in logs} == {
        (False, True),
        (True, False),
    }
    # The same state again changes nothing and logs nothing.
    api.client.put(SETTINGS, json={"enabled": False}, headers=admin(api, tenant))
    assert len(db_rows(tenant, "SELECT id FROM copilot.activity_log")) == 2
    # Platform is told each change (T9, FR-010-02); its consumer keeps the latest by time.
    events = db_rows(tenant, "SELECT data FROM copilot.outbox WHERE kind = 'ai.setting_changed'")
    assert sorted(
        (e["data"]["data"]["enabled"], e["data"]["data"]["notice_version"] or "") for e in events
    ) == [(False, ""), (True, notice.VERSION)]


def test_a_changed_notice_turns_ai_off_until_accepted_again(stack, db_rows, monkeypatch):
    """CodeAnt on #427: accepting a newer notice while AI is on was ignored."""
    api = stack["api"]
    tenant = new_id()
    author = api.as_user(tenant)
    turn_on(api, tenant)
    monkeypatch.setattr(notice, "VERSION", "2")
    # The notice changed: AI is off for everyone until an administrator accepts it.
    assert api.client.get(STATUS, headers=author).json() == {"enabled": False}
    assert api.client.post(PROBE, headers=author).json()["error"]["code"] == "ai_disabled"
    body = api.client.get(SETTINGS, headers=admin(api, tenant)).json()
    assert (body["enabled"], body["acceptedVersion"], body["noticeVersion"]) == (False, "1", "2")
    on = turn_on(api, tenant)
    assert (on["enabled"], on["acceptedVersion"]) == (True, "2")
    assert api.client.post(PROBE, headers=author).status_code == 200
    logs = db_rows(tenant, "SELECT before, after FROM copilot.activity_log ORDER BY at, id")
    assert [x["after"]["noticeVersion"] for x in logs] == ["1", "2"]
    assert logs[1]["before"] == {"enabled": False, "noticeVersion": "1"}
    # Accepting the same notice again changes nothing.
    turn_on(api, tenant)
    assert len(db_rows(tenant, "SELECT id FROM copilot.activity_log")) == 2


def test_settings_need_configuration_access(stack):
    api = stack["api"]
    tenant = new_id()
    author = api.as_user(tenant)
    assert api.client.get(SETTINGS, headers=author).status_code == 403
    r = api.client.put(
        SETTINGS, json={"enabled": True, "noticeVersion": notice.VERSION}, headers=author
    )
    assert r.status_code == 403
    viewer = api.as_user(tenant, ai_settings=("view",))
    assert api.client.get(SETTINGS, headers=viewer).status_code == 200
    assert api.client.put(SETTINGS, json={"enabled": False}, headers=viewer).status_code == 403


def test_ac_010_07_allowance_used_answers_429_with_the_reset(stack, migrated_db):
    """The stack's allowance is 10,000 tokens a month; NOW is 6 January 2027."""
    from psycopg import sql

    api = stack["api"]
    tenant = new_id()
    turn_on(api, tenant)
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant)))
        conn.execute(
            "INSERT INTO copilot.ai_usage (tenant_id, month, input_tokens, output_tokens,"
            " requests) VALUES (%s, %s, 6000, 3999, 12)",
            (tenant, date(2027, 1, 1)),
        )
    usage = api.client.get(SETTINGS, headers=admin(api, tenant)).json()["usage"]
    assert usage == {
        "used": 9999,
        "allowance": 10000,
        "remaining": 1,
        "resetsAt": "2027-02-01T00:00:00Z",
    }
    assert api.client.post(PROBE, headers=api.as_user(tenant)).status_code == 200
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant)))
        conn.execute("UPDATE copilot.ai_usage SET output_tokens = 4000")
    r = api.client.post(PROBE, headers=api.as_user(tenant))
    assert r.status_code == 429
    error = r.json()["error"]
    assert error["code"] == "ai_allowance_used"
    assert "01 February 2027" in error["message"]
    assert error["details"] == {"resetsAt": "2027-02-01T00:00:00+00:00"}


def test_other_tenants_settings_are_separate(stack):
    """AC-010-08: one tenant's switch never turns on AI for another."""
    api = stack["api"]
    a, b = new_id(), new_id()
    turn_on(api, a)
    assert api.client.get(STATUS, headers=api.as_user(b)).json() == {"enabled": False}
    assert api.client.post(PROBE, headers=api.as_user(b)).status_code == 403
