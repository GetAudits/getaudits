"""A failed question set to notify emails its people (019 T2; FR-019-05; AC-019-04; plan A6)."""

from .test_consumer import BOB, CAL, ROLE, run, setup, submitted  # noqa: F401 (fixture)

DOOR = {
    "id": "d" * 32,
    "text": "Door shut?",
    "answer": "No",
    "action_required": False,
    "notify_user_ids": [BOB, CAL],
    "notify_role_ids": [ROLE],
}


def test_ac_019_04_each_person_gets_one_email_naming_the_question(
    tenant,
    in_tenant,
    db_rows,
    setup,  # noqa: F811
):
    _, mail, handlers = setup
    run(in_tenant, handlers, submitted(tenant, 95, failed_questions=[DOOR]))
    assert sorted(e.to for e in mail.sent) == ["bob@example.test", "cal@example.test"]
    text = mail.sent[0].text
    for part in ("Fire safety", "Site One", "Door shut?", "No"):
        assert part in text
    keys = db_rows(tenant, "SELECT key, link FROM notifications.items ORDER BY user_id")
    assert {k["key"] for k in keys} == {"question_failed"}
    assert all(k["link"].startswith("/reports/") for k in keys)


def test_questions_without_notify_send_nothing(tenant, in_tenant, setup):  # noqa: F811
    _, mail, handlers = setup
    run(in_tenant, handlers, submitted(tenant, 95))
    assert mail.sent == []


def test_an_administrator_can_switch_question_failed(api, tenant):
    """The key is allowed in the settings table, so turning it off is stored (FR-019-05)."""
    admin = api.as_user(
        tenant, ("notification_setting:portal:view", "notification_setting:portal:edit")
    )
    off = api.client.put(
        "/api/notifications/system-notifications/question_failed",
        json={"enabled": False, "channels": ["email"], "userControlled": True},
        headers=admin,
    )
    assert off.status_code == 200, off.text
    items = api.client.get("/api/notifications/system-notifications", headers=admin).json()
    row = next(i for i in items["items"] if i["key"] == "question_failed")
    assert row["enabled"] is False and row["channels"] == ["email"]
