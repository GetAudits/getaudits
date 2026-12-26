"""Help requests and the staff console (027 T1; AC-027-01 to 10)."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from getaudits_platform.billing import parse_catalogue
from getaudits_platform.settings import BillingSetup
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql

P = "/api/platform"
HELP, STAFF = f"{P}/help/requests", f"{P}/staff"
CATALOGUE = """[{"code": "starter", "name": "Starter", "features": ["feat:audits"], "liteSeats": 10,
 "guestSeats": 10, "cycles": {"yearly": {"providerPlanId": null, "amountPaise": 100}}}]"""


class Outbox:
    def __init__(self) -> None:
        self.sent = []

    def send(self, email) -> None:
        self.sent.append(email)


@pytest.fixture(scope="module")
def world(api, seed_factory, migrated_db):
    """`ours` is GetAudits' own organisation; `one` and `two` are customers."""
    ours, customers = seed_factory()["a"], seed_factory()
    app = api.client.app
    with migrated_db.admin() as conn:
        code = conn.execute(
            "SELECT code FROM platform.tenants WHERE id = %s", (ours["tenant_id"],)
        ).fetchone()[0]
        # Staff answer nothing without a second step (033).
        conn.execute(
            "UPDATE platform.users SET second_step_at = now() WHERE tenant_id = %s",
            (ours["tenant_id"],),
        )
    saved = (app.state.staff_tenant, app.state.mail, app.state.support_email, app.state.billing)
    mail = Outbox()
    app.state.staff_tenant, app.state.mail = code, mail
    app.state.support_email = "help@getaudits.example"
    app.state.billing = BillingSetup(None, "", parse_catalogue(CATALOGUE))
    yield {"ours": ours, "one": customers["a"], "two": customers["b"], "mail": mail}
    app.state.staff_tenant, app.state.mail, app.state.support_email, app.state.billing = saved


@pytest.fixture
def owner(api, world):
    return api.as_user(world["ours"], "owner")


def ask(api, headers, **over):
    body = {"kind": "how_to", "title": "Add a company", "body": "How do I do it?"} | over
    r = api.client.post(HELP, json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def on_trial(db, tenant, days):
    with db.admin() as conn:
        conn.execute(
            "INSERT INTO platform.tenant_plans (tenant_id, plan_code, expires_at, source)"
            " VALUES (%s, 'trial', now() + make_interval(days => %s), 'trial')"
            " ON CONFLICT (tenant_id) DO UPDATE SET plan_code = 'trial', source = 'trial',"
            " payment_state = 'ok', expires_at = excluded.expires_at",
            (tenant["tenant_id"], days),
        )


# The customer's side


def test_a_person_asks_and_reads_only_their_own_requests(api, world):
    """AC-027-01, 02."""
    auditor = api.as_user(world["one"], "auditor")
    made = ask(api, auditor, page="/audits")
    assert made["status"] == "open" and made["page"] == "/audits"
    assert [m["fromStaff"] for m in made["messages"]] == [False]
    assert world["mail"].sent[-1].to == "help@getaudits.example"
    url = f"{HELP}/{made['id']}"
    assert api.client.get(url, headers=auditor).status_code == 200
    # The Owner sees everyone's; another person, and another organisation, see nothing.
    assert api.client.get(url, headers=api.as_user(world["one"], "owner")).status_code == 200
    assert api.client.get(url, headers=api.as_user(world["one"], "admin")).status_code == 404
    assert api.client.get(url, headers=api.as_user(world["two"], "owner")).status_code == 404


def test_writing_again_opens_a_solved_request(api, world):
    auditor = api.as_user(world["one"], "auditor")
    url = f"{HELP}/{ask(api, auditor)['id']}"
    assert api.client.post(f"{url}/close", headers=auditor).json()["status"] == "closed"
    again = api.client.post(f"{url}/messages", json={"body": "Still stuck"}, headers=auditor).json()
    assert (again["status"], len(again["messages"])) == ("open", 2)


def test_one_person_cannot_fill_the_inbox(api, world, migrated_db):
    admin = api.as_user(world["two"], "admin")
    for _ in range(20):
        ask(api, admin)
    r = api.client.post(HELP, json={"kind": "idea", "title": "x", "body": "y"}, headers=admin)
    assert (r.status_code, r.json()["error"]["code"]) == (429, "too_many_requests")
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.help_requests SET status = 'closed', closed_at = now()"
            " WHERE tenant_id = %s",
            (world["two"]["tenant_id"],),
        )


# Who is staff


ROUTES = ["overview", "customers", "requests", "people?email=a@b.example", "announcements", "team"]


@pytest.mark.parametrize("route", [*ROUTES, "log"])
def test_staff_pages_do_not_exist_for_customers(api, world, route):
    """AC-027-03: not even for an Owner, and not for GetAudits' own people who are not staff."""
    for who in (api.as_user(world["one"], "owner"), api.as_user(world["ours"], "auditor")):
        assert api.client.get(f"{STAFF}/{route}", headers=who).status_code == 404


def test_me_says_what_a_member_of_staff_may_open(api, world, owner):
    mine = api.client.get(f"{P}/me", headers=owner).json()["entitlement"]["policies"]
    assert "staff:team:edit" in mine["feat:staff"]["actionScopes"]
    theirs = api.client.get(f"{P}/me", headers=api.as_user(world["one"], "owner")).json()
    assert "feat:staff" not in theirs["entitlement"]["policies"]


def test_roles_limit_what_staff_do(api, world, owner):
    """AC-027-04."""
    team = f"{STAFF}/team"
    email = api.client.get(f"{P}/me", headers=api.as_user(world["ours"], "admin")).json()["user"]
    added = api.client.post(team, json={"email": email["email"], "role": "support"}, headers=owner)
    assert added.status_code == 201, added.text
    support = api.as_user(world["ours"], "admin")
    customer = f"{STAFF}/customers/{world['one']['tenant_id']}"
    assert api.client.get(customer, headers=support).status_code == 200
    longer = {"days": 3, "reason": "Asked"}
    assert (
        api.client.post(f"{customer}/trial-days", json=longer, headers=support).status_code == 403
    )
    assert api.client.get(f"{STAFF}/log", headers=support).status_code == 403
    # Nobody changes their own access; a product owner can end someone else's.
    me = api.client.get(f"{P}/me", headers=owner).json()["user"]["id"]
    assert (
        api.client.patch(f"{team}/{me}", json={"active": False}, headers=owner).status_code == 409
    )
    ended = api.client.patch(f"{team}/{email['id']}", json={"active": False}, headers=owner)
    assert ended.status_code == 200
    assert api.client.get(customer, headers=support).status_code == 404


def test_the_database_checks_staff_again(migrated_db, world):
    """The functions return nothing to a caller who is not active staff in the tenant set."""
    one = world["one"]
    for name in ("staff_customers(%s)", "staff_requests(%s)", "staff_find_person(%s, 'a@b.c')"):
        with migrated_db.app() as conn, conn.transaction():
            conn.execute(
                sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(one["tenant_id"]))
            )
            rows = conn.execute(
                sql.SQL("SELECT * FROM platform.{}").format(sql.SQL(name)),
                (one["users"]["owner"]["id"],),
            ).fetchall()
        assert rows == [], name


def test_what_staff_did_cannot_be_changed(migrated_db):
    with migrated_db.app() as conn:
        for table in ("staff_log", "staff_notes", "help_messages"):
            for verb in ("UPDATE platform.{} SET id = id", "DELETE FROM platform.{}"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                    conn.execute(sql.SQL(verb).format(sql.Identifier(table)))


# Customers


def test_customers_and_what_needs_a_decision(api, world, owner, migrated_db):
    """AC-027-05."""
    on_trial(migrated_db, world["two"], 3)

    def found_by(tenant):
        # By code: the other tests' organisations fill more than one page.
        params = {"search": tenant["code"], "size": 100}
        got = api.client.get(f"{STAFF}/customers", params=params, headers=owner).json()
        return {c["id"]: c for c in got["items"]}

    ids = found_by(world["one"]) | found_by(world["two"]) | found_by(world["ours"])
    assert world["ours"]["tenant_id"] not in ids
    assert ids[world["two"]["tenant_id"]]["trial"] is True
    trials = api.client.get(
        f"{STAFF}/customers", params={"group": "trial", "size": 100}, headers=owner
    ).json()
    assert {c["trial"] for c in trials["items"]} == {True}
    name = ids[world["one"]["tenant_id"]]["code"]
    found = api.client.get(f"{STAFF}/customers", params={"search": name}, headers=owner).json()
    assert world["one"]["tenant_id"] in {c["id"] for c in found["items"]}
    # A percent sign is a letter to look for, not a wildcard.
    assert api.client.get(f"{STAFF}/customers?search=%25", headers=owner).json()["total"] == 0

    seen = api.client.get(f"{STAFF}/overview", headers=owner).json()
    assert seen["totals"]["trials"] >= 1 and len(seen["joined"]) == 6
    assert sum(m["count"] for m in seen["joined"]) == seen["totals"]["organisations"]


def test_a_customer_who_has_just_joined_is_not_at_risk(api, world, owner, migrated_db):
    """FR-027-08: never used counts from the day they joined."""
    on_trial(migrated_db, world["two"], 10)
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.users SET last_active_at = NULL WHERE tenant_id = %s",
            (world["two"]["tenant_id"],),
        )
    url = f"{STAFF}/customers/{world['two']['tenant_id']}"
    assert api.client.get(url, headers=owner).json()["health"] == "trial"
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.tenants SET created_at = now() - interval '6 days' WHERE id = %s",
            (world["two"]["tenant_id"],),
        )
    assert api.client.get(url, headers=owner).json()["health"] == "trial_quiet"


def test_one_customer_shows_counts_and_no_audits(api, world, owner):
    got = api.client.get(f"{STAFF}/customers/{world['one']['tenant_id']}", headers=owner).json()
    assert got["companies"] > 0 and got["locations"] > 0
    assert {s["licenceType"] for s in got["seats"]} == {"FULL", "LITE", "GUEST"}
    assert not {"audits", "photos", "reports", "answers"} & set(got)
    assert api.client.get(f"{STAFF}/customers/{new_id()}", headers=owner).status_code == 404


def test_a_longer_trial_is_logged_on_both_sides(api, world, owner, migrated_db):
    """AC-027-06."""
    on_trial(migrated_db, world["two"], 2)
    url = f"{STAFF}/customers/{world['two']['tenant_id']}"
    before = api.client.get(url, headers=owner).json()
    r = api.client.post(
        f"{url}/trial-days", json={"days": 7, "reason": "Asked by phone"}, headers=owner
    )
    assert r.status_code == 200, r.text
    moved = datetime.fromisoformat(r.json()["expiresAt"]) - datetime.fromisoformat(
        before["expiresAt"]
    )
    assert moved == timedelta(days=7)
    assert r.json()["log"][0]["detail"] == "7 more days. Asked by phone"
    with migrated_db.admin() as conn:
        row = conn.execute(
            "SELECT user_id, user_name FROM platform.activity_log WHERE tenant_id = %s"
            " AND action = 'trial_extended'",
            (world["two"]["tenant_id"],),
        ).fetchone()
    assert row == (None, "GetAudits support")


def test_a_plan_set_by_hand(api, world, owner, migrated_db):
    """AC-027-07."""
    url = f"{STAFF}/customers/{world['two']['tenant_id']}"
    until = (datetime.now(UTC) + timedelta(days=365)).date().isoformat()
    body = {
        "plan": "starter",
        "cycle": "yearly",
        "expiresOn": until,
        "fullLicences": 25,
        "reason": "Pays by invoice",
    }
    assert (
        api.client.put(f"{url}/plan", json=body | {"plan": "gold"}, headers=owner).status_code
        == 422
    )
    past = api.client.put(f"{url}/plan", json=body | {"expiresOn": "2020-01-01"}, headers=owner)
    assert past.status_code == 422
    r = api.client.put(f"{url}/plan", json=body, headers=owner)
    assert r.status_code == 200, r.text
    got = r.json()
    assert (got["plan"], got["trial"]) == ("Starter", False)
    assert {s["licenceType"]: s["limit"] for s in got["seats"]} == {
        "FULL": 25,
        "LITE": 10,
        "GUEST": 10,
    }
    # One that pays by card is left to the payments.
    with migrated_db.admin() as conn:
        conn.execute(
            "INSERT INTO platform.subscriptions (id, tenant_id, provider_id,"
            " plan_code, cycle, full_licences, status, requested_by)"
            " VALUES (%s, %s, %s, 'starter', 'yearly', 5, 'active', %s)",
            (
                new_id(),
                world["two"]["tenant_id"],
                f"sub_{new_id()[:14]}",
                world["two"]["users"]["owner"]["id"],
            ),
        )
    refused = api.client.put(f"{url}/plan", json=body, headers=owner)
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "paid_by_card")


def test_finding_a_person_needs_the_whole_address(api, world, owner, migrated_db):
    """AC-027-08."""
    # The other suites' tenants share the usual test addresses.
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.users SET email = %s WHERE tenant_id = %s AND id = %s",
            (
                f"find.{new_id()}@example.com",
                world["one"]["tenant_id"],
                world["one"]["users"]["auditor"]["id"],
            ),
        )
    who = api.client.get(f"{P}/me", headers=api.as_user(world["one"], "auditor")).json()["user"]
    find = lambda text: api.client.get(  # noqa: E731 (short and used once)
        f"{STAFF}/people", params={"email": text}, headers=owner
    ).json()["items"]
    assert who["id"] in {p["id"] for p in find(who["email"].upper())}
    assert find(who["email"][:-3]) == []
    with migrated_db.admin() as conn:
        seen = conn.execute(
            "SELECT count(*) FROM platform.activity_log WHERE tenant_id = %s"
            " AND action = 'staff_lookup' AND entity_id = %s",
            (world["one"]["tenant_id"], who["id"]),
        ).fetchone()[0]
    assert seen == 1


# The inbox


def test_a_request_from_question_to_answer(api, world, owner):
    """AC-027-09."""
    auditor = api.as_user(world["one"], "auditor")
    made = ask(api, auditor, title="Report never arrives", kind="fault")
    inbox = api.client.get(
        f"{STAFF}/requests", params={"search": f"HR-{made['number']}"}, headers=owner
    ).json()
    assert [r["id"] for r in inbox["items"]] == [made["id"]] and inbox["unanswered"] >= 1
    customer = f"{STAFF}/customers/{world['one']['tenant_id']}"
    url = f"{customer}/requests/{made['id']}"
    noted = api.client.post(
        f"{customer}/notes",
        json={"body": "Typo in the address", "requestId": made["id"]},
        headers=owner,
    )
    assert noted.status_code == 200, noted.text
    urgent = api.client.patch(url, json={"urgent": True}, headers=owner).json()
    assert urgent["urgent"] is True and urgent["status"] == "open"
    done = api.client.post(f"{url}/messages", json={"body": "Please check it."}, headers=owner)
    assert done.status_code == 200, done.text
    got = done.json()
    assert got["status"] == "waiting" and got["answeredAt"] and got["assigneeId"]
    assert [n["body"] for n in got["notes"]] == ["Typo in the address"]
    assert "Please check it." in world["mail"].sent[-1].text

    # The customer sees the answer, a first name, and never the note.
    seen = api.client.get(f"{HELP}/{made['id']}", headers=auditor)
    assert seen.json()["messages"][-1]["fromStaff"] is True
    assert seen.json()["messages"][-1]["author"] == "Demo from GetAudits"
    assert "Typo" not in seen.text
    # Through another customer's address the request is not found.
    other = f"{STAFF}/customers/{world['two']['tenant_id']}/requests/{made['id']}"
    assert api.client.get(other, headers=owner).status_code == 404


def test_an_email_that_fails_does_not_lose_the_question(api, world, monkeypatch):
    monkeypatch.setattr(world["mail"], "send", lambda email: 1 / 0)
    ask(api, api.as_user(world["one"], "auditor"))


# Announcements


def test_a_customer_connection_cannot_write_an_announcement(world, migrated_db):
    """Defence in depth: the table's own policy asks for the tenant that has staff."""
    with migrated_db.app() as conn:
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(world["one"]["tenant_id"]))
        with pytest.raises(psycopg.errors.InsufficientPrivilege, match="row-level security"):
            conn.execute(
                "INSERT INTO platform.announcements (id, kind, title, audience, starts_at,"
                " ends_at) VALUES (%s, 'new', 'x', 'everyone', now(), now())",
                (new_id(),),
            )


def test_an_announcement_reaches_the_people_it_is_for(api, world, owner):
    """AC-027-10."""
    now = datetime.now(UTC)
    body = {
        "kind": "planned",
        "title": f"Short pause {new_id()[:6]}",
        "body": "Ten minutes.",
        "audience": "owners",
        "startsAt": (now - timedelta(hours=1)).isoformat(),
        "endsAt": (now + timedelta(hours=1)).isoformat(),
    }
    url = f"{STAFF}/announcements"
    made = api.client.post(url, json=body, headers=owner)
    assert (made.status_code, made.json()["state"]) == (201, "showing")

    def told(kind):
        me = api.client.get(f"{P}/me", headers=api.as_user(world["one"], kind)).json()
        return body["title"] in [a["title"] for a in me["announcements"]]

    assert told("owner") and not told("auditor")
    over = body | {"endsAt": (now - timedelta(minutes=1)).isoformat()}
    ended = api.client.put(f"{url}/{made.json()['id']}", json=over, headers=owner)
    assert ended.json()["state"] == "ended" and not told("owner")
    wrong = body | {"endsAt": body["startsAt"]}
    assert api.client.post(url, json=wrong, headers=owner).status_code == 422


def test_the_log_says_who_did_what(api, world, owner):
    log = api.client.get(f"{STAFF}/log", params={"size": 100}, headers=owner).json()
    assert {"answer", "lookup", "plan", "trial", "note", "team"} <= {
        r["action"] for r in log["items"]
    }


def test_no_change_without_its_line_in_the_staff_log(api, world, owner, migrated_db, monkeypatch):
    """FR-027-07: when the log cannot be written, the customer keeps the trial they had."""
    on_trial(migrated_db, world["two"], 3)
    url = f"{STAFF}/customers/{world['two']['tenant_id']}"
    before = api.client.get(url, headers=owner).json()["expiresAt"]

    async def broken(*_args, **_kwargs):
        raise ApiError(503, "log_unavailable", "The staff log is not available")

    monkeypatch.setattr("getaudits_platform.staff.log_staff", broken)
    refused = api.client.post(
        f"{url}/trial-days", json={"days": 7, "reason": "Asked for more time"}, headers=owner
    )
    assert refused.status_code == 503
    assert api.client.get(url, headers=owner).json()["expiresAt"] == before
