"""Invitations from sending to joining (033 T2; FR-033-01 to 03, 05 to 07, 09 to 11, 14, 16 to 18;
AC-033-01 to 10, 12 to 17)."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from getaudits_joining import emails
from getaudits_joining.remind import make_sweep, tenants_to_remind
from getaudits_shared.db import make_pool
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalRefusal
from getaudits_shared.sweeper import sweep_all

PASSWORD = "Harbour-lamp-42"
ROLE = "d" * 32
API = "/api/joining"


def invite(w, *emails, headers=None, path="/invitations", message=None, **extra):
    people = [
        {"email": e, "firstName": "Ines", "roleId": ROLE, "licenceType": "LITE", **extra}
        for e in emails
    ]
    body = {"people": people} | ({"message": message} if message is not None else {})
    return w.client.post(f"{API}{path}", json=body, headers=headers or w.me)


def one(w, email="ines@example.com", **extra) -> str:
    """Invite one person and return the invitation's id."""
    r = invite(w, email, **extra)
    assert r.status_code == 200, r.text
    found = r.json()["people"][0]
    assert found["code"] is None and found["sent"] is True, found
    return found["id"]


def look(w, link, address=None):
    headers = {"x-getaudits-visitor": address or w.address}
    return w.client.post(f"{API}/join/look", json={"link": link}, headers=headers)


def join(w, link, address=None, **extra):
    body = {
        "link": link,
        "firstName": "Ines",
        "lastName": "Duarte",
        "password": PASSWORD,
        "acceptTerms": True,
        **extra,
    }
    headers = {"x-getaudits-visitor": address or w.address}
    return w.client.post(f"{API}/join/accept", json=body, headers=headers)


def act(w, invitation_id, action, headers=None, staff=False):
    base = f"{API}/staff/invitations" if staff else f"{API}/invitations"
    return w.client.post(f"{base}/{invitation_id}/{action}", headers=headers or w.me)


def code(r) -> str:
    return r.json()["error"]["code"]


def listed(w, headers=None, path="/invitations", **params):
    r = w.client.get(f"{API}{path}", params=params, headers=headers or w.me)
    assert r.status_code == 200, r.text
    return r.json()


def test_an_invitation_offers_what_was_chosen_and_makes_nobody(world):
    one(world, locationIds=["a" * 32], message="Welcome Ines!\nStart on Monday.")
    email = world.mail.to("ines@example.com")[0]
    assert email.subject == "Amelia Hart invited you to Harbour & Vale"
    assert "Welcome Ines!<br>Start on Monday." in email.html
    assert "Harbour &amp; Vale" in email.html
    assert email.html.count("https://app.example.com/join#") == 1

    seen = look(world, world.mail.link("ines@example.com")).json()
    assert (seen["state"], seen["kind"], seen["role"]) == ("waiting", "person", "Auditor")
    assert seen["companyName"] == "Harbour & Vale" and seen["locationNames"] == ["Alfama"]
    assert seen["passwordRules"][0]["code"] == "length"
    # AC-033-01: opening it does not use it up, and nobody was made.
    assert look(world, world.mail.link("ines@example.com")).json()["state"] == "waiting"
    assert {op for op, _, _ in world.platform.calls} == {"may_invite"}
    row = listed(world)["items"][0]
    assert row["sentAt"] and row["openedAt"] and not row["acceptedAt"]


def test_joining_uses_the_link_once(world, db_rows):
    invitation = one(world)
    link = world.mail.link("ines@example.com")
    look(world, link)
    r = join(world, link)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "kind": "person",
        "email": "ines@example.com",
        "companyCode": "harbour-vale",
    }
    asked = world.platform.asked("join_person")[0]
    assert asked["invitation_id"] == invitation and asked["invited_by"] == "1" * 32
    assert (asked["role_id"], asked["licence_type"]) == (ROLE, "LITE")
    # AC-033-02
    over = look(world, link).json()
    assert over["state"] == "accepted" and over["email"] is None and over["passwordRules"] == []
    again = join(world, link)
    assert again.status_code == 409 and code(again) == "accepted"
    assert len(world.platform.asked("join_person")) == 1
    assert "accepted your invitation" in world.mail.to("amelia@example.com")[0].text

    # FR-033-14, and neither the password nor any link is kept anywhere.
    log = db_rows(world.a, "SELECT * FROM joining.activity_log ORDER BY at, action")
    assert sorted(r["action"] for r in log) == ["join", "open", "send"]
    kept = json.dumps(
        [
            db_rows(world.a, f"SELECT * FROM joining.{t}")  # noqa: S608  (fixed names)
            for t in ("activity_log", "invitations", "outbox")
        ],
        default=str,
    )
    assert PASSWORD not in kept and link.split(".")[1] not in kept


def test_a_double_click_makes_one_person(world):
    one(world)
    link = world.mail.link("ines@example.com")
    with ThreadPoolExecutor(2) as pool:
        answers = sorted(r.status_code for r in pool.map(lambda _: join(world, link), range(2)))
    assert answers == [200, 409]
    assert len(world.platform.made) == 1


def test_a_lost_answer_is_finished_by_pressing_join_again(world):
    one(world)
    link = world.mail.link("ines@example.com")
    world.platform.down = True
    r = join(world, link)
    assert r.status_code == 503 and code(r) == "platform_unavailable"
    assert PASSWORD not in r.text
    world.platform.down = False
    assert join(world, link).status_code == 200


def test_every_unknown_link_gets_the_same_answer(world):
    one(world)
    link = world.mail.link("ines@example.com")
    tenant, secret = link.split(".")
    changed = secret[:-2] + ("AA" if secret[-2:] != "AA" else "BB")
    wrong = [
        f"{tenant}.{changed}",
        link[:-5],
        f"{world.b}.{secret}",
        "hello",
        f"{new_id()}.{'x' * 43}",
    ]
    answers = [look(world, w, address=f"n{i}") for i, w in enumerate(wrong)]
    answers += [join(world, w, address=f"n{i}") for i, w in enumerate(wrong)]
    bodies = {json.dumps({**r.json()["error"], "requestId": ""}) for r in answers}
    assert {r.status_code for r in answers} == {404} and len(bodies) == 1


def test_sending_again_ends_the_old_link(world):
    invitation = one(world)
    first = world.mail.link("ines@example.com")
    r = act(world, invitation, "send-again")
    assert r.status_code == 200 and r.json()["sent"] is True
    assert look(world, first).status_code == 404
    copied = act(world, invitation, "link").json()["link"]
    assert look(world, world.mail.link("ines@example.com")).status_code == 404
    assert copied.startswith("https://app.example.com/join#")
    assert look(world, copied.split("#")[1]).json()["state"] == "waiting"


def test_a_link_is_only_made_for_someone_who_could_send_it_themselves(world):
    """Copying a link would otherwise hand over access the person may not give (FR-033-07)."""
    invitation = one(world)
    lower = world.as_user(world.a, user_id="2" * 32, name="Less Access")
    world.platform.refuse["may_invite"] = InternalRefusal("forbidden", "Not allowed")
    for action in ("link", "send-again"):
        r = act(world, invitation, action, headers=lower)
        assert r.status_code == 403, action
    assert look(world, world.mail.link("ines@example.com")).json()["state"] == "waiting"
    world.platform.refuse.clear()
    act(world, invitation, "send-again", headers=lower)
    assert join(world, world.mail.link("ines@example.com")).status_code == 200
    assert world.platform.asked("join_person")[0]["invited_by"] == "2" * 32


def test_withdrawn_and_expired_links_say_why(world):
    invitation = one(world)
    link = world.mail.link("ines@example.com")
    assert act(world, invitation, "withdraw").json()["state"] == "withdrawn"
    assert look(world, link).json()["state"] == "withdrawn"
    assert code(join(world, link)) == "withdrawn"
    assert code(act(world, invitation, "send-again")) == "withdrawn"

    late = one(world)  # the address is free again
    link = world.mail.link("ines@example.com")
    world.clock.now += timedelta(days=7)
    assert look(world, link).json()["state"] == "expired"
    assert code(join(world, link)) == "expired"
    assert listed(world)["counts"]["expired"] == 1
    assert act(world, late, "send-again").json()["invitation"]["state"] == "waiting"
    assert join(world, world.mail.link("ines@example.com")).status_code == 200


def test_a_new_invitation_replaces_one_that_ran_out(world):
    one(world)
    world.clock.now += timedelta(days=8)
    one(world)
    assert listed(world)["counts"] == {
        "to_confirm": 0,
        "waiting": 1,
        "expired": 0,
        "accepted": 0,
        "withdrawn": 1,
    }


def test_the_platforms_refusal_is_passed_on_and_the_link_still_works(world):
    one(world)
    link = world.mail.link("ines@example.com")
    for reason in ("no_seats", "inviter_gone", "email_in_use"):
        world.platform.refuse["join_person"] = InternalRefusal(reason, "Because.")
        r = join(world, link)
        assert (r.status_code, code(r)) == (409, reason)
    world.platform.refuse.clear()
    assert join(world, link).status_code == 200


def test_the_server_names_the_broken_password_rule(world):
    one(world)
    link = world.mail.link("ines@example.com")
    r = join(world, link, password="harbour-42")
    assert r.status_code == 422 and r.json()["error"]["details"] == {"rules": ["upper"]}
    assert "harbour-42" not in r.text
    assert world.platform.asked("join_person") == []
    assert join(world, link, acceptTerms=False).status_code == 422
    assert join(world, link, firstName=" ").status_code == 422
    assert join(world, link).status_code == 200


def test_ten_tries_a_minute_from_one_address(world):
    answers = [look(world, "nothing").status_code for _ in range(12)]
    assert answers == [404] * 10 + [429] * 2
    assert look(world, "nothing", address="another").status_code == 404


def test_each_person_in_a_list_gets_a_reason_and_the_rest_are_sent(world):
    one(world, "waiting@example.com")
    world.platform.emails_in_use = {"taken@example.com"}
    asked = ["new@example.com", "taken@example.com", "waiting@example.com"]
    checked = invite(world, *asked, path="/invitations/check").json()["people"]
    assert [p["code"] for p in checked] == [None, "email_in_use", "already_invited"]
    assert all(p["reason"] for p in checked[1:])
    assert world.mail.to("new@example.com") == []

    sent = invite(world, *asked).json()["people"]
    assert [p["sent"] for p in sent] == [True, None, None]
    assert len(world.mail.to("new@example.com")) == 1
    # FR-033-02: open invitations are counted against the free licences.
    assert world.platform.asked("may_invite")[-1]["waiting"] == {"LITE": 1}
    act(world, sent[0]["id"], "send-again")
    assert world.platform.asked("may_invite")[-1]["waiting"] == {"LITE": 1}


def test_an_email_that_cannot_be_sent_is_shown_and_can_be_sent_again(world):
    world.mail.broken = True
    found = invite(world, "ines@example.com").json()["people"][0]
    assert found["sent"] is False and found["code"] is None
    assert listed(world)["items"][0]["sentAt"] is None
    world.mail.broken = False
    assert act(world, found["id"], "send-again").json()["sent"] is True


def test_someone_invited_the_old_way_gets_a_link(world):
    body = {"people": [{"userId": "f" * 32}]}
    r = world.client.post(f"{API}/invitations", json=body, headers=world.me).json()
    assert r["people"][0]["sent"] is True
    assert "choose your password" in world.mail.to("old@example.com")[0].text
    assert join(world, world.mail.link("old@example.com")).status_code == 200
    assert world.platform.asked("join_person")[0]["user_id"] == "f" * 32


def test_settings_decide_the_time_the_domains_and_the_message(world):
    settings = {"days": 14, "remind": False, "domains": ["@Example.com"], "message": "Welcome."}
    saved = world.client.put(f"{API}/settings", json=settings, headers=world.me)
    assert saved.json() == {**settings, "domains": ["example.com"]}
    assert world.client.get(f"{API}/settings", headers=world.me).json() == saved.json()
    found = invite(world, "ines@example.com", "x@elsewhere.test").json()["people"]
    assert [p["code"] for p in found] == [None, "domain"]
    assert "Welcome." in world.mail.to("ines@example.com")[0].text
    ends = listed(world)["items"][0]["endsAt"]
    assert ends.startswith((world.clock.now + timedelta(days=14)).strftime("%Y-%m-%d"))

    for bad in ({"days": 5}, {"domains": ["not a domain"]}):
        r = world.client.put(f"{API}/settings", json=settings | bad, headers=world.me)
        assert r.status_code == 422, bad
    viewer = world.as_user(world.a, users=("view", "create"))
    r = world.client.put(f"{API}/settings", json=settings, headers=viewer)
    assert r.status_code == 403


@pytest.mark.parametrize("text", ["see https://a.test", "go to www.a.test", "visit bad-site.com"])
def test_a_message_cannot_carry_a_web_address(world, text):
    r = invite(world, "ines@example.com", message=text)
    assert (r.status_code, code(r)) == (422, "message_link")


def test_only_people_who_may_create_users_see_or_send(world):
    viewer = world.as_user(world.a, users=("view",))
    assert invite(world, "ines@example.com", headers=viewer).status_code == 403
    for path in ("/invitations", "/settings"):
        assert world.client.get(f"{API}{path}", headers=viewer).status_code == 403
        assert world.client.get(f"{API}{path}").status_code == 401


def test_nothing_crosses_between_organisations(world):
    """AC-033-09."""
    invitation = one(world)
    assert listed(world, headers=world.them)["total"] == 0
    for action in ("send-again", "link", "withdraw"):
        assert act(world, invitation, action, headers=world.them).status_code == 404
    assert look(world, world.mail.link("ines@example.com")).json()["state"] == "waiting"


def test_the_list_is_paged_searched_and_counted(world):
    for n in range(5):
        world.clock.now += timedelta(minutes=1)
        one(world, f"p{n}@example.com")
    act(world, listed(world)["items"][0]["id"], "withdraw")
    page = listed(world, size=2, page=2)
    assert [i["email"] for i in page["items"]] == ["p2@example.com", "p1@example.com"]
    assert (page["total"], page["totalPages"]) == (5, 3)
    assert listed(world, state="waiting")["total"] == 4
    assert listed(world, q="P3@")["total"] == 1 and listed(world, q="%")["total"] == 0


def test_a_day_has_a_limit(world, monkeypatch):
    monkeypatch.setattr("getaudits_joining.invite.EMAILS_A_DAY", 2)
    assert invite(world, "a@example.com", "b@example.com").status_code == 200
    r = invite(world, "c@example.com")
    assert (r.status_code, code(r)) == (429, "daily_limit")


# Staff


def company(w, email="asha@example.com", headers=None, **extra):
    body = {
        "companyName": "Saffron Kitchens",
        "email": email,
        "firstName": "Asha",
        "lastName": "Rao",
        "trialDays": 30,
        **extra,
    }
    return w.client.post(f"{API}/staff/invitations/companies", json=body, headers=headers or w.me)


def colleague(w, role="support", email="cole@example.com", headers=None):
    return w.client.post(
        f"{API}/staff/invitations/colleagues",
        json={"email": email, "role": role},
        headers=headers or w.me,
    )


def test_a_company_is_made_when_its_owner_joins(world):
    r = company(world)
    assert r.status_code == 201 and r.json()["sent"] is True, r.text
    email = world.mail.to("asha@example.com")[0]
    assert email.subject == "Your GetAudits account for Saffron Kitchens is ready to start"
    assert "30 day trial" in email.text
    assert "Invited: asha@example.com" in world.platform.asked("staff_invite")[-1]["note"]
    link = world.mail.link("asha@example.com")
    assert look(world, link).json()["trialDays"] == 30
    assert join(world, link).json()["kind"] == "company"
    op, tenant, args = world.platform.calls[-1]
    assert op == "join_company" and tenant == args["new_tenant_id"] != world.a
    assert args["trial_days"] == 30


def test_support_may_not_offer_more_or_invite_colleagues(world):
    """AC-033-10."""
    world.platform.staff_role = "support"
    assert code(company(world)) == "trial_length"
    assert company(world, trialDays=14).status_code == 201
    assert code(colleague(world)) == "forbidden"
    world.platform.staff_role = None
    assert company(world).status_code == 404
    listing = world.client.get(f"{API}/staff/invitations", headers=world.me)
    assert listing.status_code == 404


def test_a_company_does_not_start_when_its_sender_has_left(world):
    company(world)
    world.platform.staff_role = None
    r = join(world, world.mail.link("asha@example.com"))
    assert r.status_code == 404
    assert world.platform.asked("join_company") == []


def test_another_product_owner_must_agree_to_a_new_one(world):
    """AC-033-17."""
    world.platform.product_owners = 2
    r = colleague(world, "product_owner").json()
    assert r["sent"] is False and r["invitation"]["state"] == "to_confirm"
    invitation = r["invitation"]["id"]
    assert world.mail.sent == []
    assert code(act(world, invitation, "confirm", staff=True)) == "own_invitation"
    for action in ("send-again", "link"):
        assert code(act(world, invitation, action, staff=True)) == "to_confirm"
    second = world.as_user(world.a, user_id="2" * 32, name="Second Boss")
    assert act(world, invitation, "confirm", headers=second, staff=True).json()["sent"] is True
    assert look(world, world.mail.link("cole@example.com")).json()["role"] == "product_owner"
    assert code(act(world, invitation, "confirm", headers=second, staff=True)) == "confirmed"
    assert colleague(world, "support", "other@example.com").json()["sent"] is True


def test_staff_and_company_lists_are_apart(world):
    one(world)
    company(world)
    colleague(world)
    assert [i["kind"] for i in listed(world)["items"]] == ["person"]
    ours = listed(world, path="/staff/invitations")
    assert sorted(i["kind"] for i in ours["items"]) == ["company", "staff"]
    assert listed(world, path="/staff/invitations", kind="company")["total"] == 1
    staff_one = next(i["id"] for i in ours["items"] if i["kind"] == "staff")
    assert act(world, staff_one, "link").status_code == 404
    assert act(world, staff_one, "withdraw", staff=True).json()["state"] == "withdrawn"


def test_a_failed_staff_note_keeps_nothing(world):
    real = world.platform.staff_invite

    def no_note(**args):
        if args.get("note"):
            raise InternalRefusal("busy", "Later.")
        return real(**args)

    world.platform.staff_invite = no_note
    assert company(world).status_code == 503
    assert world.mail.sent == []
    assert listed(world, path="/staff/invitations")["total"] == 0


def test_staff_have_a_daily_limit_of_companies(world, monkeypatch):
    monkeypatch.setattr("getaudits_joining.invite.COMPANIES_A_DAY", 1)
    assert company(world).status_code == 201
    assert code(company(world, "b@example.com")) == "daily_limit"
    other = world.as_user(world.a, user_id="2" * 32)
    assert company(world, "b@example.com", headers=other).status_code == 201


# The daily job


def sweep(w):
    async def run():
        pool = make_pool(conninfo=w.url, min_size=1, max_size=1)
        await pool.open()
        try:
            return await sweep_all(pool, tenants_to_remind, make_sweep(w.tools), w.clock.now)
        finally:
            await pool.close()

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        return runner.run(run())


def test_one_reminder_two_days_before_the_end(world):
    email = f"{new_id()}@example.com"
    one(world, email)
    first = world.mail.link(email)
    sweep(world)
    assert len(world.mail.to(email)) == 1
    world.clock.now += timedelta(days=5)

    world.mail.broken = True
    sweep(world)
    assert look(world, first).json()["state"] == "waiting"  # nothing changed
    world.mail.broken = False
    sweep(world)
    sweep(world)
    sent = world.mail.to(email)
    assert len(sent) == 2 and sent[1].subject.startswith("Reminder: ")
    assert look(world, first).status_code == 404
    assert join(world, world.mail.link(email)).status_code == 200


def test_no_reminder_when_it_is_switched_off(world):
    email = f"{new_id()}@example.com"
    off = {"days": 7, "remind": False, "domains": [], "message": ""}
    world.client.put(f"{API}/settings", json=off, headers=world.me)
    one(world, email)
    world.clock.now += timedelta(days=6)
    sweep(world)
    assert len(world.mail.to(email)) == 1


@pytest.mark.parametrize(
    "text",
    ["go to evil.io", "evil.co/now", "203.0.113.9", "Shop.museum", "WWW.x", "bücher.example"],
)
def test_every_kind_of_web_address_is_found(text):
    assert emails.has_web_address(text)


@pytest.mark.parametrize(
    "text", ["Start at 9.30, e.g. on Monday.", "See you there. Bring boots.", "Floor 2.1, v1.2.3"]
)
def test_ordinary_writing_is_not_a_web_address(text):
    assert not emails.has_web_address(text)
