"""Third parties: emailed codes, sessions and their own actions only (006 T11; FR-006-20 to 22;
BR-006-08; AC-006-05; plan A12)."""

import re
import uuid
from datetime import timedelta

from .helpers import NOW, configuration

ACTIONS = "/api/actions/actions"
PUBLIC = "/api/actions/public"
INDEPENDENT = {
    "assignmentRules": {"allowIndependentActions": True, "allowMultipleAssignees": False},
}


def email_action(api, tenant, platform, email, settings=None, title="Fix the gate") -> dict:
    admin = api.as_user(tenant)
    configuration(api, admin, settings={**INDEPENDENT, **(settings or {})})
    place = platform.add_place(tenant)
    r = api.client.post(
        ACTIONS,
        json={
            "source": "ad_hoc",
            "locationId": place["location_id"],
            "title": title,
            "assignees": [{"email": email, "name": "Outside"}],
        },
        headers=admin,
    )
    assert r.status_code == 201, r.text
    return r.json()


def ask_code(api, tenant, email):
    return api.client.post(f"{PUBLIC}/codes", json={"tenantId": tenant, "email": email})


def code_in(mail, email) -> str:
    return re.search(r"\b(\d{6})\b", mail.to(email)[-1].text).group(1)


def sign_in(api, tenant, email, code):
    return api.client.post(
        f"{PUBLIC}/sessions", json={"tenantId": tenant, "email": email, "code": code}
    )


def session(api, tenant, mail, email) -> dict:
    assert ask_code(api, tenant, email).status_code == 202
    r = sign_in(api, tenant, email, code_in(mail, email))
    assert r.status_code == 200, r.text
    return {"Authorization": f"ThirdParty {r.json()['token']}"}


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def test_the_right_code_opens_only_that_emails_actions(api, tenant, platform, mail):
    """AC-006-05."""
    one = email_action(api, tenant, platform, "sam@example.com", title="Fix the gate")
    two = email_action(api, tenant, platform, "sam@example.com", title="Paint the fence")
    kims = email_action(api, tenant, platform, "kim@example.com")
    r = ask_code(api, tenant, "Sam@Example.com")
    assert r.status_code == 202
    [sent] = mail.to("sam@example.com")
    code = code_in(mail, "sam@example.com")
    assert "10 minutes" in sent.text
    token = sign_in(api, tenant, "sam@example.com", code).json()["token"]
    h = {"Authorization": f"ThirdParty {token}"}
    r = api.client.get(f"{PUBLIC}/actions", headers=h)
    assert r.status_code == 200, r.text
    assert sorted(a["id"] for a in r.json()) == sorted([one["id"], two["id"]])
    assert "assignees" not in r.json()[0]
    assert "raisedByName" not in r.json()[0]
    assert api.client.get(f"{PUBLIC}/actions/{kims['id']}", headers=h).status_code == 404
    assert api.client.get(f"{PUBLIC}/actions/{one['id']}", headers=h).status_code == 200
    # The ordinary API does not take a third-party session.
    assert api.client.get(f"{ACTIONS}/{one['id']}", headers=h).status_code == 401


def test_five_wrong_codes_lock_the_code(api, tenant, platform, mail):
    email_action(api, tenant, platform, "sam@example.com")
    ask_code(api, tenant, "sam@example.com")
    code = code_in(mail, "sam@example.com")
    for _ in range(5):
        r = sign_in(api, tenant, "sam@example.com", wrong(code))
        assert r.status_code == 401
        assert r.json()["error"]["code"] == "invalid_code"
    assert sign_in(api, tenant, "sam@example.com", code).status_code == 401


def test_codes_are_hashed_single_use_and_expire(api, tenant, platform, mail, db_rows):
    email_action(api, tenant, platform, "sam@example.com")
    ask_code(api, tenant, "sam@example.com")
    code = code_in(mail, "sam@example.com")
    [row] = db_rows(tenant, "SELECT code_hash, expires_at FROM actions.third_party_codes")
    assert code not in row["code_hash"]
    assert row["expires_at"] == NOW + timedelta(minutes=10)
    db_rows(
        tenant,
        "UPDATE actions.third_party_codes SET expires_at = %s RETURNING id",
        (NOW - timedelta(seconds=1),),
    )
    assert sign_in(api, tenant, "sam@example.com", code).status_code == 401
    ask_code(api, tenant, "sam@example.com")
    fresh = code_in(mail, "sam@example.com")
    assert sign_in(api, tenant, "sam@example.com", fresh).status_code == 200
    assert sign_in(api, tenant, "sam@example.com", fresh).status_code == 401, "used once"


def test_a_new_code_replaces_the_last_one(api, tenant, platform, mail):
    email_action(api, tenant, platform, "sam@example.com")
    ask_code(api, tenant, "sam@example.com")
    first = code_in(mail, "sam@example.com")
    ask_code(api, tenant, "sam@example.com")
    second = code_in(mail, "sam@example.com")
    if first != second:
        assert sign_in(api, tenant, "sam@example.com", first).status_code == 401
    assert sign_in(api, tenant, "sam@example.com", second).status_code == 200


def test_answers_are_the_same_whoever_asks_and_sending_is_limited(api, tenant, platform, mail):
    email_action(api, tenant, platform, "sam@example.com")
    for email in ("nobody@example.com",):
        assert ask_code(api, tenant, email).status_code == 202
    assert ask_code(api, uuid.uuid4().hex, "sam@example.com").status_code == 202
    assert ask_code(api, "not-a-tenant", "sam@example.com").status_code == 202
    assert mail.sent == []
    for _ in range(4):
        assert ask_code(api, tenant, "sam@example.com").status_code == 202
    assert len(mail.to("sam@example.com")) == 3


def test_third_party_works_and_submits_their_action(
    api, tenant, platform, mail, db_rows, in_tenant
):
    """FR-006-22; a new submission starts with no approval (009 T4, CodeAnt on #405)."""
    action = email_action(api, tenant, platform, "sam@example.com")
    h = session(api, tenant, mail, "sam@example.com")
    base = f"{PUBLIC}/actions/{action['id']}"
    r = api.client.post(f"{base}/start", json={}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_progress"
    r = api.client.post(
        f"{base}/evidence", json={"kind": "note", "note": "Hinge ordered"}, headers=h
    )
    assert r.status_code == 201, r.text
    r = api.client.put(
        f"{base}/resolution",
        json={"rootCause": "Worn hinge", "resolutionSummary": "Replaced"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    # As after an approval of an earlier submission rejected it.
    in_tenant(
        tenant,
        lambda cur: cur.execute(
            "UPDATE actions.actions SET approval_status = 'rejected', approval_id = %s"
            " WHERE id = %s",
            ("8" * 32, action["id"]),
        ),
    )
    r = api.client.post(f"{base}/submit", json={}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "submitted"
    seen = api.client.get(f"{ACTIONS}/{action['id']}", headers=api.as_user(tenant)).json()
    assert seen["approvalStatus"] == "none"
    assert seen["submittedByName"] == "sam@example.com"
    assert seen["submittedBy"] is None
    names = db_rows(
        tenant,
        "SELECT action, user_id, user_name FROM actions.activity_log WHERE entity_id = %s",
        (action["id"],),
    )
    assert {(n["action"], n["user_id"]) for n in names} >= {("submit", None), ("start", None)}
    assert api.client.get(f"{base}/evidence", headers=h).json()[0]["note"] == "Hinge ordered"


def test_third_party_extensions_need_their_setting(api, tenant, platform, mail):
    off = email_action(api, tenant, platform, "sam@example.com")
    h = session(api, tenant, mail, "sam@example.com")
    later = (NOW + timedelta(days=10)).isoformat()
    body = {"requestedDueAt": later, "reason": "Parts arrive late"}
    r = api.client.post(f"{PUBLIC}/actions/{off['id']}/extensions", json=body, headers=h)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "extensions_off"
    on = email_action(
        api, tenant, platform, "sam@example.com", settings={"allowThirdPartyExtensions": True}
    )
    r = api.client.post(f"{PUBLIC}/actions/{on['id']}/extensions", json=body, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["requestedByName"] == "sam@example.com"


def test_sessions_end_expire_and_stay_in_their_tenant(api, tenant, platform, mail, db_rows):
    email_action(api, tenant, platform, "sam@example.com")
    h = session(api, tenant, mail, "sam@example.com")
    token = h["Authorization"].split(" ", 1)[1]
    other = uuid.uuid4().hex
    moved = {"Authorization": f"ThirdParty {other}{token[32:]}"}
    assert api.client.get(f"{PUBLIC}/actions", headers=moved).status_code == 401
    for bad in ({}, {"Authorization": "Bearer x"}, {"Authorization": "ThirdParty nope"}):
        assert api.client.get(f"{PUBLIC}/actions", headers=bad).status_code == 401
    [row] = db_rows(tenant, "SELECT token_hash, expires_at FROM actions.third_party_sessions")
    assert token not in row["token_hash"]
    assert row["expires_at"] == NOW + timedelta(hours=8)
    assert api.client.post(f"{PUBLIC}/sessions/end", json={}, headers=h).status_code == 204
    assert api.client.get(f"{PUBLIC}/actions", headers=h).status_code == 401
    h2 = session(api, tenant, mail, "sam@example.com")
    db_rows(
        tenant,
        "UPDATE actions.third_party_sessions SET expires_at = %s WHERE revoked_at IS NULL"
        " RETURNING id",
        (NOW - timedelta(seconds=1),),
    )
    assert api.client.get(f"{PUBLIC}/actions", headers=h2).status_code == 401


def test_a_closed_action_shows_in_the_closed_tab(api, tenant, platform, mail, db_rows):
    action = email_action(api, tenant, platform, "sam@example.com")
    h = session(api, tenant, mail, "sam@example.com")
    db_rows(
        tenant,
        "UPDATE actions.actions SET status = 5, closed_at = %s WHERE id = %s RETURNING id",
        (NOW, action["id"]),
    )
    todo = api.client.get(f"{PUBLIC}/actions", params={"tab": "todo"}, headers=h).json()
    closed = api.client.get(f"{PUBLIC}/actions", params={"tab": "closed"}, headers=h).json()
    assert (todo, [a["id"] for a in closed]) == ([], [action["id"]])
