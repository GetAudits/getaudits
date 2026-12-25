"""Who is signed in (feature 031 T1; FR-031-01 to 06, 14; AC-031-01 to 03, 06, 08)."""

import uuid
from types import SimpleNamespace

import pytest
from getaudits_platform.sessions import device_name

API = "/api/platform"
PHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15"
    " (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
LAPTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko)"
    " Chrome/131.0.0.0 Safari/537.36"
)


@pytest.fixture(scope="module")
def two(seed_factory):
    return seed_factory()


@pytest.fixture
def tenant(two):
    return next(iter(two.values())) if isinstance(two, dict) else two[0]


@pytest.fixture
def other(two):
    return list(two.values())[1] if isinstance(two, dict) else two[1]


@pytest.fixture
def sign_in(api):
    """Headers of a new sign-in: every token of it holds the same session id."""

    def make(tenant, kind, agent=LAPTOP, **extra):
        user = tenant["users"][kind]
        origin = str(uuid.uuid4())
        token = api.issuer.mint(user["sub"], tenant["tenant_id"], origin_jti=origin)
        headers = {"Authorization": f"Bearer {token}", "User-Agent": agent, **extra}
        assert api.client.get(f"{API}/me", headers=headers).status_code == 200
        return headers

    return make


def _mine(api, headers):
    r = api.client.get(f"{API}/me/sessions", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _current(api, headers):
    return next(s for s in _mine(api, headers) if s["current"])


@pytest.mark.parametrize(
    ("agent", "name"),
    [
        (PHONE, "Safari on iPhone"),
        (LAPTOP, "Chrome on Windows"),
        (LAPTOP + " Edg/131.0.0.0", "Edge on Windows"),
        (
            "Mozilla/5.0 (Android 15; Mobile; rv:133.0) Gecko/133.0 Firefox/133.0",
            "Firefox on Android",
        ),
        ("", "Unknown device"),
    ],
)
def test_a_device_has_a_name_people_know(agent, name):
    assert device_name(agent) == name


def test_a_person_sees_where_they_are_signed_in(api, tenant, sign_in):
    phone = sign_in(tenant, "auditor", PHONE, **{"CloudFront-Viewer-Country": "PT"})
    laptop = sign_in(tenant, "auditor")
    current = _current(api, laptop)
    assert current["device"] == "Chrome on Windows" and current["country"] is None
    lost = _current(api, phone)
    assert (lost["device"], lost["country"]) == ("Safari on iPhone", "PT")
    ids = {s["id"] for s in _mine(api, laptop)}
    assert {current["id"], lost["id"]} <= ids


def test_ending_a_lost_phone_refuses_it_at_once_everywhere_on_the_platform(api, tenant, sign_in):
    phone, laptop = sign_in(tenant, "auditor", PHONE), sign_in(tenant, "auditor")
    lost = _current(api, phone)["id"]
    r = api.client.post(f"{API}/me/sessions/{lost}/end", headers=laptop)
    assert (r.status_code, r.json()) == (200, {"ended": 1})
    refused = api.client.get(f"{API}/me", headers=phone)
    assert (refused.status_code, refused.json()["error"]["code"]) == (401, "signed_out")
    # No new access for any other service, while the other device still gets it.
    asked = {
        h: api.client.get(f"{API}/me/access-grant?service=audits", headers=v)
        for h, v in (("phone", phone), ("laptop", laptop))
    }
    assert (asked["phone"].status_code, asked["laptop"].status_code) == (401, 200)
    # A second click does nothing more.
    again = api.client.post(f"{API}/me/sessions/{lost}/end", headers=laptop)
    assert again.json() == {"ended": 0}


def test_end_others_keeps_this_one(api, tenant, sign_in):
    old, here = sign_in(tenant, "auditor"), sign_in(tenant, "auditor")
    assert api.client.post(f"{API}/me/sessions/end-others", headers=here).json()["ended"] >= 1
    assert api.client.get(f"{API}/me", headers=old).status_code == 401
    assert [s["current"] for s in _mine(api, here)] == [True]


def test_a_person_cannot_end_someone_elses_as_their_own(api, tenant, sign_in):
    admin, auditor = sign_in(tenant, "admin"), sign_in(tenant, "auditor")
    sid = _current(api, admin)["id"]
    assert api.client.post(f"{API}/me/sessions/{sid}/end", headers=auditor).status_code == 404
    assert api.client.post(f"{API}/sessions/{sid}/end", headers=auditor).status_code == 403
    assert api.client.get(f"{API}/sessions", headers=auditor).status_code == 403


def test_an_administrator_ends_a_persons_sessions_but_never_an_owners(
    api, tenant, sign_in, migrated_db
):
    owner, admin, auditor = (sign_in(tenant, k) for k in ("owner", "admin", "auditor"))
    listed = api.client.get(f"{API}/sessions?size=100", headers=admin)
    assert listed.status_code == 200, listed.text
    owned = _current(api, owner)["id"]
    row = next(s for s in listed.json()["items"] if s["id"] == owned)
    assert row["isOwner"] is True and row["canEnd"] is False
    assert api.client.post(f"{API}/sessions/{owned}/end", headers=admin).status_code == 403
    owner_id = tenant["users"]["owner"]["id"]
    assert api.client.post(f"{API}/users/{owner_id}/sessions/end", headers=admin).status_code == 403
    person = tenant["users"]["auditor"]["id"]
    r = api.client.post(f"{API}/users/{person}/sessions/end", headers=admin)
    assert r.status_code == 200 and r.json()["ended"] >= 1
    assert api.client.get(f"{API}/me", headers=auditor).status_code == 401
    with migrated_db.admin() as conn:
        logged = conn.execute(
            "SELECT after::text FROM platform.activity_log WHERE tenant_id = %s"
            " AND entity_type = 'session' AND action = 'end' ORDER BY at DESC LIMIT 1",
            (tenant["tenant_id"],),
        ).fetchone()
    assert person in logged[0]


def test_an_owner_ends_an_administrators_session(api, tenant, sign_in):
    owner, admin = sign_in(tenant, "owner"), sign_in(tenant, "admin")
    sid = _current(api, admin)["id"]
    assert api.client.post(f"{API}/sessions/{sid}/end", headers=owner).json() == {"ended": 1}
    assert api.client.get(f"{API}/me", headers=admin).status_code == 401


def test_search_and_status(api, tenant, sign_in):
    owner, phone = sign_in(tenant, "owner"), sign_in(tenant, "auditor", PHONE)
    sid = _current(api, phone)["id"]
    get = lambda q: api.client.get(f"{API}/sessions?size=100&{q}", headers=owner).json()  # noqa: E731
    assert sid in {s["id"] for s in get("search=iphone")["items"]}
    assert get("search=%25%25")["total"] == 0
    api.client.post(f"{API}/sessions/{sid}/end", headers=owner)
    assert sid not in {s["id"] for s in get("")["items"]}
    ended = next(s for s in get("status=ended")["items"] if s["id"] == sid)
    assert ended["status"] == "ended" and ended["canEnd"] is False


def test_another_tenant_sees_and_ends_nothing(api, tenant, other, sign_in):
    here, there = sign_in(tenant, "auditor"), sign_in(other, "owner")
    sid = _current(api, here)["id"]
    items = api.client.get(f"{API}/sessions?status=all&size=100", headers=there).json()["items"]
    assert sid not in {s["id"] for s in items}
    assert api.client.post(f"{API}/sessions/{sid}/end", headers=there).status_code == 404
    person = tenant["users"]["auditor"]["id"]
    assert api.client.post(f"{API}/users/{person}/sessions/end", headers=there).status_code == 404
    assert api.client.get(f"{API}/me", headers=here).status_code == 200


def test_an_ended_session_cannot_renew_and_its_cookie_is_revoked(api, tenant, sign_in, monkeypatch):
    headers = sign_in(tenant, "auditor", PHONE)
    token = headers["Authorization"].removeprefix("Bearer ")
    revoked = []
    monkeypatch.setattr(
        api.identity,
        "refresh",
        lambda **_: SimpleNamespace(
            id_token=token, access_token=token, refresh_token="held", expires_in=3600
        ),
    )
    monkeypatch.setattr(
        api.identity,
        "end_session",
        lambda *, refresh_token, client_id: revoked.append(refresh_token),
    )
    renew = lambda: api.client.post(  # noqa: E731
        f"{API}/sign-in/refresh", headers={"Cookie": "ga_session=held"}
    )
    assert renew().status_code == 200
    owner = sign_in(tenant, "owner")
    sid = _current(api, headers)["id"]
    api.client.post(f"{API}/sessions/{sid}/end", headers=owner)
    r = renew()
    assert (r.status_code, r.json()["error"]["code"]) == (401, "signed_out")
    assert revoked == ["held"]


def test_signing_out_leaves_the_list(api, tenant, sign_in):
    here, gone = sign_in(tenant, "auditor"), sign_in(tenant, "auditor", PHONE)
    sid = _current(api, gone)["id"]
    r = api.client.post(f"{API}/sign-in/end", headers={"Authorization": gone["Authorization"]})
    assert r.status_code == 204
    assert sid not in {s["id"] for s in _mine(api, here)}


def test_a_session_older_than_the_limit_must_sign_in_again(api, tenant, sign_in, migrated_db):
    owner, auditor = sign_in(tenant, "owner"), sign_in(tenant, "auditor")
    sid = _current(api, auditor)["id"]
    body = {
        "passwordSignIn": True,
        "mobileSignIn": False,
        "passwordExpiryDays": 0,
        "sessionMaxHours": 12,
    }
    r = api.client.put(f"{API}/governance/sign-in", headers=owner, json=body)
    assert r.status_code == 200 and r.json()["sessionMaxHours"] == 12
    assert api.client.get(f"{API}/me", headers=auditor).status_code == 200
    with migrated_db.admin() as conn:
        conn.execute(
            "UPDATE platform.user_sessions SET started_at = now() - interval '13 hours'"
            " WHERE id = %s",
            (sid,),
        )
    assert api.client.get(f"{API}/me", headers=auditor).status_code == 401
    # An older page leaves the limit out: the saved choice stays.
    del body["sessionMaxHours"]
    r = api.client.put(f"{API}/governance/sign-in", headers=owner, json=body)
    assert r.json()["sessionMaxHours"] == 12
    body["sessionMaxHours"] = 0
    api.client.put(f"{API}/governance/sign-in", headers=owner, json=body)
