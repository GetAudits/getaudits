"""The guard in front of every service (026 T1; AC-026-01 to 05)."""

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from getaudits_shared.edge import (
    Counter,
    EdgeRules,
    from_site,
    install_edge_guard,
    visitor_address,
)

SITE = "https://app.example.com"
PAGE = {"Sec-Fetch-Site": "same-origin", "Referer": f"{SITE}/audits"}
EDGE = {"X-GetAudits-Edge": "s3cret"}


def client(**rules) -> TestClient:
    app = FastAPI()
    install_edge_guard(
        app,
        "/api/x",
        open_paths=("/api/x/keys.json",),
        site_free_paths=("/api/x/webhook", "/api/x/files/"),
        rules=EdgeRules(**rules),
    )

    @app.get("/api/x/{name}")
    @app.post("/api/x/{name}")
    def answer(name: str) -> dict[str, str]:
        return {"name": name}

    @app.get("/api/x/files/{token}")
    def file(token: str) -> dict[str, str]:
        return {"token": token}

    @app.get("/api/x/stream/parts")
    def stream() -> StreamingResponse:
        return StreamingResponse(iter(["a", "b"]), media_type="text/plain")

    return TestClient(app)


def test_without_settings_nothing_is_refused():
    assert EdgeRules.from_env({}) == EdgeRules()
    assert client().get("/api/x/audits").status_code == 200


def test_a_call_that_skips_the_site_is_refused():
    c = client(secrets=("s3cret", "older"))
    refused = c.get("/api/x/audits")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "not_from_site"
    assert c.get("/api/x/audits", headers={"X-GetAudits-Edge": "guess"}).status_code == 403
    assert c.get("/api/x/audits", headers=EDGE).status_code == 200
    assert c.get("/api/x/audits", headers={"X-GetAudits-Edge": "older"}).status_code == 200


def test_open_paths_need_nothing_and_a_webhook_needs_only_the_site():
    c = client(secrets=("s3cret",), origins=(SITE,))
    assert c.get("/api/x/health").status_code == 200
    assert c.get("/api/x/keys.json").status_code == 200
    assert c.get("/api/x/healthy", headers=EDGE).status_code == 403
    assert c.post("/api/x/webhook").status_code == 403
    assert c.post("/api/x/webhook", headers=EDGE).status_code == 200


@pytest.mark.parametrize(
    ("headers", "allowed"),
    [
        (PAGE, True),
        ({"Sec-Fetch-Site": "same-origin"}, True),
        ({"Origin": SITE}, True),  # an older browser, from a page
        ({"Referer": f"{SITE}/home"}, True),
        ({}, False),  # a script
        ({"Sec-Fetch-Site": "none"}, False),  # typed into the address bar
        ({"Sec-Fetch-Site": "cross-site", "Origin": "https://copy.example.net"}, False),
        # A copy on a developer's machine that forwards its calls to the site.
        ({"Sec-Fetch-Site": "same-origin", "Referer": "http://localhost:3000/"}, False),
        ({"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:3000"}, False),
        ({"Origin": "null"}, False),
        ({"Referer": "https://app.example.com.evil.example/"}, False),
    ],
)
def test_only_pages_of_the_site_may_call(headers, allowed):
    assert from_site({k.lower(): v for k, v in headers.items()}, (SITE,)) is allowed
    status = client(origins=(SITE,)).get("/api/x/audits", headers=headers).status_code
    assert status == (200 if allowed else 403)


def test_one_address_is_slowed_down_and_others_are_not():
    c = client(per_minute=3)
    one, two = {"X-GetAudits-Visitor": "198.51.100.1"}, {"X-GetAudits-Visitor": "198.51.100.2"}
    assert [c.get("/api/x/audits", headers=one).status_code for _ in range(4)] == [200] * 3 + [429]
    refused = c.get("/api/x/audits", headers=one)
    assert 1 <= int(refused.headers["retry-after"]) <= 61
    assert refused.json()["error"]["code"] == "too_many_requests"
    assert c.get("/api/x/audits", headers=two).status_code == 200


def test_the_count_starts_again_each_minute():
    now = [0.0]
    counter = Counter(1, clock=lambda: now[0])
    assert counter.wait("a") == 0
    assert counter.wait("a") > 0
    now[0] = 60.0
    assert counter.wait("a") == 0
    assert counter.seen == {"a": 1}


def test_a_visitor_cannot_choose_their_address():
    assert visitor_address({"x-getaudits-visitor": "198.51.100.4"}, "x") == "198.51.100.4"
    forged = {"x-forwarded-for": "1.1.1.1, 198.51.100.5, 10.0.0.1"}
    assert visitor_address(forged, "x") == "198.51.100.5"
    assert visitor_address({"x-forwarded-for": "198.51.100.6"}, "x") == "198.51.100.6"
    assert visitor_address({}, "127.0.0.1") == "127.0.0.1"
    assert visitor_address({}, None) == "unknown"


def test_a_streamed_answer_passes():
    got = client(secrets=("s3cret",), origins=(SITE,)).get(
        "/api/x/stream/parts", headers={**EDGE, **PAGE}
    )
    assert got.text == "ab"


def test_a_link_in_an_email_opens_through_the_site_only():
    """FR-026-03: the browser says the visit came from the mail program's page, or says nothing."""
    c = client(secrets=("s3cret",), origins=(SITE,))
    from_mail = {"Sec-Fetch-Site": "cross-site", "Referer": "https://mail.example.org/"}
    assert c.get("/api/x/files/abc", headers=EDGE | from_mail).status_code == 200
    assert c.get("/api/x/files/abc", headers=EDGE).status_code == 200
    assert c.get("/api/x/files/abc", headers=from_mail).status_code == 403  # around the site
    assert c.get("/api/x/audits", headers=EDGE | from_mail).status_code == 403
