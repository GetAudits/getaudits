"""Forgot password (feature 034 T1; FR-034-02 to 10; AC-034-01 to 07, 09, 10, 12)."""

import logging
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from getaudits_platform.password_reset import ResetLinks
from getaudits_platform.sign_in_limits import SignInLimits
from getaudits_platform.sign_up import SignUpConfig

API = "/api/platform"
RESET = f"{API}/sign-in/reset"
OLD, NEW = "Right-password-1", "A-new-password-2"


class Mail:
    def __init__(self) -> None:
        self.sent, self.fail = [], False

    def send(self, email) -> None:
        if self.fail:
            raise RuntimeError(f"not sent to {email.to}")
        self.sent.append(email)


@pytest.fixture(autouse=True)
def mail(api, migrated_db):
    state, box = api.client.app.state, Mail()
    changed = {
        "mail": box,
        "public_origin": "https://app.example.test",
        "sign_up": SignUpConfig(hash_key="k" * 40),
        "reset_seconds": 0,
    }
    before = {name: getattr(state, name) for name in changed}
    for name, value in changed.items():
        setattr(state, name, value)
    with migrated_db.admin() as conn:
        conn.execute("DELETE FROM platform.sign_in_failures")
    yield box
    for name, value in before.items():
        setattr(state, name, value)


@pytest.fixture(scope="module")
def tenant(seed_factory):
    return seed_factory()["a"]


@pytest.fixture
def person(api, tenant, migrated_db):
    """The tenant's auditor under a fresh address, with an account at the fake sign-in service."""
    user, email = tenant["users"]["auditor"], f"r{uuid.uuid4().hex[:10]}@example.test"
    with migrated_db.admin() as conn:
        conn.execute("UPDATE platform.users SET email = %s WHERE id = %s", (email, user["id"]))
        conn.execute("DELETE FROM platform.password_resets WHERE user_id = %s", (user["id"],))
    account = {"sub": user["sub"], "enabled": True, "tenant_id": tenant["tenant_id"]}
    api.identity.users[email] = account
    api.identity.sign_in_passwords[email] = OLD
    yield SimpleNamespace(email=email, id=user["id"], sub=user["sub"], tenant=tenant["tenant_id"])
    api.identity.users.pop(email)
    api.identity.sign_in_passwords.pop(email)
    api.identity.second_steps.pop(email, None)


def ask(api, email):
    return api.client.post(RESET, json={"email": email})


def links(mail):
    found = (re.search(r"/reset-password#(\S+)", m.text) for m in mail.sent)
    return [f[1] for f in found if f]


def new_link(api, mail, person):
    assert ask(api, person.email).status_code == 202
    return links(mail)[-1]


def set_password(api, link, password=NEW):
    return api.client.post(f"{RESET}/set", json={"link": link, "newPassword": password})


def look(api, link):
    return api.client.post(f"{RESET}/look", json={"link": link})


def over(response):
    return (response.status_code, response.json()["error"]["code"]) == (404, "reset_link_over")


def sign_in(api, email, password):
    return api.client.post(f"{API}/sign-in/password", json={"email": email, "password": password})


def test_known_and_unknown_addresses_get_the_same_answer(api, mail, person):
    known, unknown = ask(api, person.email.upper()), ask(api, "nobody@example.test")
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert known.status_code == 202
    assert [m.to for m in mail.sent] == [person.email]


def test_every_answer_takes_the_same_least_time(api, person):
    api.client.app.state.reset_seconds = 0.4
    for email in (person.email, "nobody@example.test"):
        start = time.perf_counter()
        ask(api, email)
        assert time.perf_counter() - start >= 0.35


def test_a_link_shows_its_address_and_sets_the_password_once(api, mail, person, migrated_db):
    link = new_link(api, mail, person)
    shown = look(api, link)
    assert shown.status_code == 200, shown.text
    assert shown.json()["email"] == person.email
    assert {r["code"] for r in shown.json()["passwordRules"]} >= {"length", "symbol"}

    done = set_password(api, link)
    assert (done.status_code, done.json()) == (200, {"email": person.email})
    assert sign_in(api, person.email, OLD).status_code == 401
    assert "tokens" in sign_in(api, person.email, NEW).json()
    assert mail.sent[-1].subject == "Your GetAudits password was changed"

    assert over(set_password(api, link, "Another-password-3")) and over(look(api, link))
    assert "tokens" in sign_in(api, person.email, NEW).json()
    with migrated_db.admin() as conn:
        rows = conn.execute(
            "SELECT user_id, coalesce(after::text, '') FROM platform.activity_log"
            " WHERE action = 'reset_password' AND entity_id = %s",
            (person.id,),
        ).fetchall()
        assert conn.execute(
            "SELECT password_changed_at > now() - interval '1 minute' FROM platform.users"
            " WHERE id = %s",
            (person.id,),
        ).fetchone()[0]
    assert rows[-1][0] == person.id
    assert NEW not in str(rows) and link not in str(rows)


def test_an_old_link_is_refused(api, mail, person, migrated_db):
    link = new_link(api, mail, person)
    with migrated_db.admin() as conn:
        conn.execute("UPDATE platform.password_resets SET ends_at = now() - interval '1 second'")
    assert over(look(api, link)) and over(set_password(api, link))
    assert api.identity.sign_in_passwords[person.email] == OLD


def test_changed_cut_and_unknown_links_answer_as_a_used_one(api, mail, person):
    link = new_link(api, mail, person)
    other_tenant = f"{uuid.uuid4().hex}.{link.split('.')[1]}"
    flipped = link[:-1] + ("A" if link[-1] != "A" else "B")
    answers = [look(api, bad) for bad in (flipped, link[:-5], "x", other_tenant)]
    assert all(over(a) for a in answers)
    assert len({a.json()["error"]["message"] for a in answers}) == 1
    assert look(api, link).status_code == 200


def test_using_one_link_ends_the_others(api, mail, person):
    first, second = new_link(api, mail, person), new_link(api, mail, person)
    assert look(api, first).status_code == 200
    assert set_password(api, second).status_code == 200
    assert over(set_password(api, first, "Another-password-3"))


def test_two_links_used_at_once_set_one_password(api, mail, person):
    pair = [new_link(api, mail, person), new_link(api, mail, person)]
    with ThreadPoolExecutor(2) as threads:
        answers = list(threads.map(lambda link: set_password(api, link), pair))
    assert sorted(a.status_code for a in answers) == [200, 404]


def test_a_weak_password_names_the_rule_and_keeps_the_link(api, mail, person):
    link = new_link(api, mail, person)
    weak = set_password(api, link, "alllowercase1!")
    assert (weak.status_code, weak.json()["error"]["code"]) == (422, "password_weak")
    assert "capital letter" in weak.json()["error"]["message"]
    assert set_password(api, link).status_code == 200


def test_a_failure_at_the_sign_in_service_keeps_the_link(api, mail, person, monkeypatch):
    from getaudits_platform.identity import IdentityError

    link = new_link(api, mail, person)

    def down(**_):
        raise IdentityError("identity_unavailable", "down")

    with monkeypatch.context() as patch:
        patch.setattr(api.identity, "set_password", down)
        assert set_password(api, link).status_code == 503
    assert set_password(api, link).status_code == 200


def test_every_earlier_sign_in_ends(api, mail, person):
    def headers(age):
        token = api.issuer.mint(
            person.sub,
            person.tenant,
            origin_jti=str(uuid.uuid4()),
            auth_time=int(time.time()) - age,
        )
        return {"Authorization": f"Bearer {token}"}

    phone, quiet, me = headers(600), headers(600), f"{API}/me"
    assert api.client.get(me, headers=phone).status_code == 200
    assert set_password(api, new_link(api, mail, person)).status_code == 200
    for before in (phone, quiet):  # `quiet` had made no request, so it was in no list
        refused = api.client.get(me, headers=before)
        assert (refused.status_code, refused.json()["error"]["code"]) == (401, "signed_out")
    assert api.client.get(me, headers=headers(0)).status_code == 200


def test_a_first_request_waits_for_a_reset_under_way(api, mail, person, monkeypatch):
    """A sign-in's first request while its person's password is being set ends signed out."""
    token = api.issuer.mint(
        person.sub, person.tenant, origin_jti=str(uuid.uuid4()), auth_time=int(time.time()) - 600
    )
    asked, answers = threading.Event(), []

    def first_request():
        asked.set()
        answers.append(api.client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"}))

    link, waiting = new_link(api, mail, person), threading.Thread(target=first_request)
    really = api.identity.set_password

    def slow(**given):
        waiting.start()
        asked.wait(5)
        time.sleep(0.5)  # the request reaches the row this reset holds
        really(**given)

    monkeypatch.setattr(api.identity, "set_password", slow)
    assert set_password(api, link).status_code == 200
    waiting.join(10)
    assert answers[0].status_code == 401


def test_the_second_step_is_still_asked_for(api, mail, person):
    api.identity.second_steps[person.email] = "JBSWY3DPEHPK3PXP"
    assert set_password(api, new_link(api, mail, person)).status_code == 200
    answer = sign_in(api, person.email, NEW).json()
    assert "secondStepSession" in answer and "tokens" not in answer


def test_a_fourth_request_in_an_hour_sends_nothing(api, mail, person, migrated_db):
    assert {ask(api, person.email).status_code for _ in range(4)} == {202}
    assert len(mail.sent) == 3
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.password_resets SET requested_at = requested_at - interval '1 hour'"
        )
    ask(api, person.email)
    assert len(mail.sent) == 4


def test_one_address_can_only_ask_so_often(api, person):
    state = api.client.app.state
    before, state.sign_in_limits = state.sign_in_limits, SignInLimits(reset=2)
    try:
        assert [ask(api, person.email).status_code for _ in range(3)] == [202, 202, 429]
        assert look(api, "x").status_code == 429
        # Signing in is counted apart.
        assert sign_in(api, person.email, OLD).status_code == 200
    finally:
        state.sign_in_limits = before


def test_only_a_keyed_hash_is_stored(api, mail, person, migrated_db):
    link = new_link(api, mail, person)
    with migrated_db.admin() as conn:
        rows = conn.execute("SELECT r::text FROM platform.password_resets r").fetchall()
    assert link.split(".")[1] not in str(rows)
    other_key = ResetLinks(key="z" * 40, origin="").read(link)[1]
    assert other_key not in str(rows)


def test_an_archived_person_gets_nothing(api, mail, person, migrated_db):
    link = new_link(api, mail, person)
    with migrated_db.admin() as conn:
        conn.execute("UPDATE platform.users SET status = 2 WHERE id = %s", (person.id,))
    try:
        assert ask(api, person.email).status_code == 202
        assert len(mail.sent) == 1
        assert over(look(api, link)) and over(set_password(api, link))
    finally:
        with migrated_db.admin() as conn:
            conn.execute("UPDATE platform.users SET status = 1 WHERE id = %s", (person.id,))


def test_a_failed_email_looks_the_same_and_logs_no_address(api, mail, person, caplog):
    mail.fail = True
    with caplog.at_level(logging.INFO):
        assert ask(api, person.email).status_code == 202
    assert "password_reset email was not sent" in caplog.text
    assert person.email not in caplog.text and "reset-password#" not in caplog.text


def test_it_says_so_when_email_is_not_set_up(api, person):
    api.client.app.state.mail = None
    known, unknown = ask(api, person.email), ask(api, "nobody@example.test")
    assert known.status_code == unknown.status_code == 503
