"""Webhooks: settings, signed delivery, retries, pause and address checks (009 T25; FR-009-31,
FR-009-32; BR-009-06; AC-009-09; plan A15)."""

import asyncio
import hashlib
import hmac
import json
import ssl
import threading
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import psycopg
import pytest
from fastapi.testclient import TestClient
from getaudits_notifications.consumer_app import make_handlers
from getaudits_notifications.internal import Platform
from getaudits_notifications.notices import Notifier
from getaudits_notifications.send import Sender
from getaudits_notifications.webhooks import (
    HttpsTransport,
    Vault,
    _PinnedHTTPS,
    clean,
    is_public,
    next_try,
    sign,
)
from getaudits_notifications.webhooks_app import create_webhooks_app
from getaudits_shared.events import Event
from getaudits_shared.ids import new_id
from psycopg import sql

from .conftest import NOW, RECEIVER, WEBHOOK_KEY, resolve
from .test_consumer import ADA, ADMIN, ORIGIN, Directory, Mail

BASE = "/api/notifications/webhooks"
LOOP = {"loop_factory": asyncio.SelectorEventLoop}
URL = "https://hooks.example.com/getaudits?team=ops"


@pytest.fixture
def receiver():
    RECEIVER.posts.clear()
    RECEIVER.statuses.clear()
    return RECEIVER


@pytest.fixture
def tenant_admin(api):
    tenant = uuid.uuid4().hex
    return tenant, api.as_user(tenant, ADMIN, user_id=ADA, name="Ada Lovelace")


def url_of(headers) -> str:
    """One receiver address per test: the sweeper serves every tenant in the test database."""
    return f"{URL}&for={hashlib.sha256(headers['X-Access-Grant'].encode()).hexdigest()[:12]}"


def posts(receiver, headers) -> list[dict]:
    return [p for p in receiver.posts if p["url"] == url_of(headers)]


def add(api, headers, **over) -> dict:
    body = {"name": "Ops hook", "url": url_of(headers), "events": ["audit.submitted"], **over}
    res = api.client.post(BASE, json=body, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def consume(in_tenant, event: Event, mail=None) -> None:
    handlers = make_handlers(Notifier(Platform(Directory()), Sender(mail or Mail()), ORIGIN))
    in_tenant(event.tenant_id, lambda cur: handlers[event.kind](cur, event))


def submitted(tenant: str, **data) -> Event:
    return Event(
        id=new_id(),
        kind="audit.submitted",
        tenant_id=tenant,
        at=NOW,
        producer="audits",
        data={"audit_id": "a" * 32, "score": 87.5, **data},
    )


def sweep(migrated_db, now: datetime, mail=None) -> dict:
    notifier = Notifier(Platform(Directory()), Sender(mail or Mail()), ORIGIN)
    app = create_webhooks_app(
        notifier,
        Vault(WEBHOOK_KEY),
        RECEIVER,
        database_url=migrated_db.app_url,
        clock=lambda: now,
        open_timeout=5,
    )
    with TestClient(app, backend_options=LOOP) as client:
        res = client.post("/events", json={"source": "aws.scheduler"})
    assert res.status_code == 200, res.text
    assert res.json()["failed"] == 0
    return res.json()


def log_of(api, headers, webhook_id) -> list[dict]:
    res = api.client.get(f"{BASE}/{webhook_id}/deliveries", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["items"]


# AC-009-09.


def test_ac_009_09_one_signed_post_is_delivered_and_logged(
    api, tenant_admin, in_tenant, migrated_db, receiver, db_rows
):
    tenant, headers = tenant_admin
    made = add(api, headers)
    secret = made["secret"]
    assert secret.startswith("whsec_") and made["webhook"]["secretHint"] == secret[-4:]
    assert "secret" not in api.client.get(f"{BASE}/{made['webhook']['id']}", headers=headers).json()
    stored = db_rows(tenant, "SELECT secret FROM notifications.webhooks")[0]["secret"]
    assert secret.encode() not in bytes(stored)

    event = submitted(tenant, share_token="tok-123", password="pw", location_code="LDN")
    consume(in_tenant, event)
    consume(in_tenant, event)  # the same event twice is one delivery
    sweep(migrated_db, NOW + timedelta(seconds=30))
    sweep(migrated_db, NOW + timedelta(minutes=2))

    assert len(posts(receiver, headers)) == 1
    post = posts(receiver, headers)[0]
    headers_sent = post["headers"]
    assert headers_sent["X-GetAudits-Event"] == "audit.submitted"
    stamp = headers_sent["X-GetAudits-Timestamp"]
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + post["body"], hashlib.sha256)
    assert headers_sent["X-GetAudits-Signature"] == f"v1={expected.hexdigest()}"
    payload = json.loads(post["body"])
    assert payload["id"] == event.id and payload["type"] == "audit.submitted"
    # BR-009-06: no tokens, codes or passwords; other data stays.
    assert payload["data"] == {"audit_id": "a" * 32, "score": 87.5, "location_code": "LDN"}

    entries = log_of(api, headers, made["webhook"]["id"])
    assert [(e["eventKind"], e["statusCode"], e["attempt"], e["ok"]) for e in entries] == [
        ("audit.submitted", 200, 1, True)
    ]
    assert entries[0]["deliveryState"] == "delivered"
    listed = api.client.get(BASE, headers=headers).json()["items"]
    assert listed[0]["lastStatusCode"] == 200


def test_ac_009_09_a_receiver_answering_500_is_tried_again(
    api, tenant_admin, in_tenant, migrated_db, receiver
):
    tenant, headers = tenant_admin
    made = add(api, headers)
    receiver.statuses[url_of(headers)] = [500, None]
    consume(in_tenant, submitted(tenant))
    sweep(migrated_db, NOW)
    sweep(migrated_db, NOW + timedelta(seconds=30))  # not due yet
    assert len(posts(receiver, headers)) == 1
    sweep(migrated_db, NOW + timedelta(minutes=1))  # no answer: tried again in 5 minutes
    sweep(migrated_db, NOW + timedelta(minutes=6))
    entries = log_of(api, headers, made["webhook"]["id"])
    assert [(e["attempt"], e["statusCode"], e["ok"]) for e in entries] == [
        (3, 200, True),
        (2, None, False),
        (1, 500, False),
    ]
    assert entries[1]["error"] == "No answer within 10 seconds"
    # The signature of each try is fresh, but the body is the same event.
    assert len({p["body"] for p in posts(receiver, headers)}) == 1
    got = api.client.get(f"{BASE}/{made['webhook']['id']}", headers=headers).json()
    assert got["consecutiveFailures"] == 0


def test_ac_009_09_a_private_address_is_refused_at_save(api, tenant_admin):
    _, headers = tenant_admin
    for url, code in [
        ("https://10.0.0.1/hook", "private_address"),
        ("https://127.0.0.1/hook", "private_address"),
        ("https://[::1]/hook", "private_address"),
        ("https://169.254.169.254/latest", "private_address"),
        ("https://localhost/hook", "private_address"),
        ("https://inside.example.com/hook", "private_address"),
        ("https://mixed.example.com/hook", "private_address"),
        ("http://hooks.example.com/hook", "not_https"),
        ("https://nowhere.example.com/hook", "unresolvable"),
        ("https://user:pw@hooks.example.com/", "invalid_url"),
    ]:
        res = api.client.post(
            BASE, json={"name": "x", "url": url, "events": ["audit.submitted"]}, headers=headers
        )
        assert res.status_code == 422, (url, res.text)
        assert res.json()["error"]["code"] == code, url
        assert res.json()["error"]["details"]["field"] == "url"


def test_a_name_that_now_points_inside_is_refused_at_delivery():
    async def inside(host: str, port: int) -> list[str]:
        return ["10.0.0.5"]

    answer = asyncio.run(HttpsTransport(inside).post(URL, b"{}", {}))
    assert answer.status_code is None and not answer.ok
    assert answer.error == "Local and private network addresses are refused"


@pytest.mark.parametrize(
    ("address", "public"),
    [
        ("93.184.216.34", True),
        ("2606:2800:220:1:248:1893:25c8:1946", True),
        ("10.1.2.3", False),
        ("172.16.0.1", False),
        ("192.168.1.1", False),
        ("127.0.0.1", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("0.0.0.0", False),  # noqa: S104 an address to refuse, not one to bind
        ("::1", False),
        ("fe80::1", False),
        ("fd00::1", False),
        ("::ffff:10.0.0.1", False),
        ("224.0.0.1", False),
        ("not-an-ip", False),
    ],
)
def test_only_public_addresses_pass(address, public):
    assert is_public(address) is public


# Retries, pause, test, secrets.


def test_tries_back_off_then_stop_after_24_hours():
    start = NOW
    waits = []
    at, attempts = start, 0
    while True:
        attempts += 1
        nxt = next_try(start, attempts, at)
        if nxt is None:
            break
        waits.append(int((nxt - at).total_seconds() // 60))
        at = nxt
    assert waits[:5] == [1, 5, 15, 60, 60]
    assert at <= start + timedelta(hours=24) < at + timedelta(minutes=60)


def test_twenty_failures_in_a_row_pause_the_webhook_and_tell_its_owner(
    api, tenant_admin, in_tenant, migrated_db, receiver, db_rows
):
    tenant, headers = tenant_admin
    made = add(api, headers)
    db_rows(
        tenant,
        "UPDATE notifications.webhooks SET consecutive_failures = 19 RETURNING id",
    )
    receiver.statuses[url_of(headers)] = [503]
    consume(in_tenant, submitted(tenant))
    mail = Mail()
    sweep(migrated_db, NOW, mail)
    got = api.client.get(f"{BASE}/{made['webhook']['id']}", headers=headers).json()
    assert got["status"] == "paused" and got["pausedReason"] == "failures"
    assert got["consecutiveFailures"] == 20
    assert [e.subject for e in mail.sent] == ["Webhook Ops hook is paused"]
    items = db_rows(tenant, "SELECT user_id, title FROM notifications.items")
    assert {"user_id": ADA, "title": "Webhook Ops hook is paused"} in items

    # Paused: new events are not queued, the waiting delivery is held, not tried.
    consume(in_tenant, submitted(tenant))
    sweep(migrated_db, NOW + timedelta(minutes=2))
    assert len(posts(receiver, headers)) == 1
    # Resumed: the waiting delivery is tried at once and the count starts again.
    body = {
        "name": "Ops hook",
        "url": url_of(headers),
        "events": ["audit.submitted"],
        "active": True,
    }
    res = api.client.put(f"{BASE}/{made['webhook']['id']}", json=body, headers=headers)
    assert res.json()["status"] == "active" and res.json()["consecutiveFailures"] == 0
    sweep(migrated_db, NOW + timedelta(minutes=3))
    assert len(posts(receiver, headers)) == 2


def test_a_pause_in_one_run_stops_the_rest_of_that_run(
    api, tenant_admin, in_tenant, migrated_db, receiver, db_rows
):
    """Two deliveries due together: the failure that pauses the webhook is the last post of the
    run, and the other delivery is held (CodeAnt on #421)."""
    tenant, headers = tenant_admin
    made = add(api, headers)
    db_rows(tenant, "UPDATE notifications.webhooks SET consecutive_failures = 19 RETURNING id")
    receiver.statuses[url_of(headers)] = [503, 503]
    consume(in_tenant, submitted(tenant))
    consume(in_tenant, submitted(tenant))
    sweep(migrated_db, NOW)
    assert len(posts(receiver, headers)) == 1
    got = api.client.get(f"{BASE}/{made['webhook']['id']}", headers=headers).json()
    assert got["status"] == "paused" and got["consecutiveFailures"] == 20
    states = db_rows(
        tenant,
        "SELECT state, attempts FROM notifications.webhook_deliveries ORDER BY attempts",
    )
    assert [r["state"] for r in states] == ["pending", "pending"]


def test_send_test_posts_now_and_never_counts_towards_pausing(api, tenant_admin, receiver):
    _, headers = tenant_admin
    made = add(api, headers)
    receiver.statuses[url_of(headers)] = [404]
    res = api.client.post(f"{BASE}/{made['webhook']['id']}/test", headers=headers)
    assert res.status_code == 200, res.text
    out = res.json()
    assert (out["eventKind"], out["statusCode"], out["ok"], out["test"]) == (
        "webhook.test",
        404,
        False,
        True,
    )
    assert out["deliveryState"] == "given_up"
    assert json.loads(posts(receiver, headers)[0]["body"])["data"]["webhookName"] == "Ops hook"
    got = api.client.get(f"{BASE}/{made['webhook']['id']}", headers=headers).json()
    assert got["consecutiveFailures"] == 0


def test_rotating_the_secret_signs_with_the_new_one(api, tenant_admin, receiver, db_rows):
    tenant, headers = tenant_admin
    made = add(api, headers)
    res = api.client.post(f"{BASE}/{made['webhook']['id']}/rotate-secret", headers=headers)
    assert res.status_code == 200, res.text
    rotated = res.json()["secret"]
    assert rotated != made["secret"] and res.json()["secretHint"] == rotated[-4:]
    api.client.post(f"{BASE}/{made['webhook']['id']}/test", headers=headers)
    post = posts(receiver, headers)[-1]
    stamp = int(post["headers"]["X-GetAudits-Timestamp"])
    assert post["headers"]["X-GetAudits-Signature"] == sign(rotated, stamp, post["body"])
    # The activity log keeps the hint, never a secret.
    rows = db_rows(tenant, "SELECT action, before, after FROM notifications.activity_log")
    assert {r["action"] for r in rows} >= {"create", "rotate_secret"}
    text = json.dumps([r["before"] for r in rows] + [r["after"] for r in rows])
    assert made["secret"] not in text and rotated not in text


def test_edit_pause_archive_and_restore(api, tenant_admin, in_tenant, migrated_db, receiver):
    tenant, headers = tenant_admin
    made = add(api, headers, events=["audit.submitted", "action.changed"])
    wid = made["webhook"]["id"]
    body = {"name": "Ops", "url": url_of(headers), "events": ["action.changed"], "active": False}
    res = api.client.put(f"{BASE}/{wid}", json=body, headers=headers)
    assert res.status_code == 200, res.text
    assert (res.json()["status"], res.json()["pausedReason"]) == ("paused", "person")
    consume(in_tenant, submitted(tenant))
    sweep(migrated_db, NOW + timedelta(minutes=1))
    assert posts(receiver, headers) == []
    archived = api.client.post(f"{BASE}/{wid}/archive", headers=headers).json()
    assert archived["status"] == "archived"
    assert api.client.get(BASE, headers=headers).json()["items"] == []
    listed = api.client.get(BASE, params={"archived": "true"}, headers=headers).json()["items"]
    assert [w["id"] for w in listed] == [wid]
    assert api.client.put(f"{BASE}/{wid}", json=body, headers=headers).status_code == 409
    restored = api.client.post(f"{BASE}/{wid}/restore", headers=headers).json()
    assert restored["status"] == "paused"


def test_names_are_unique_and_events_known(api, tenant_admin):
    _, headers = tenant_admin
    add(api, headers)
    res = api.client.post(
        BASE, json={"name": "ops HOOK", "url": URL, "events": ["audit.submitted"]}, headers=headers
    )
    assert res.status_code == 409 and res.json()["error"]["code"] == "name_taken"
    res = api.client.post(
        BASE, json={"name": "Other", "url": URL, "events": ["user.deleted"]}, headers=headers
    )
    assert res.status_code == 422
    events = api.client.get(f"{BASE}/events", headers=headers).json()
    assert "audit.submitted" in {e["kind"] for e in events}


def test_view_access_reads_but_changes_nothing(api, tenant_admin):
    tenant, headers = tenant_admin
    made = add(api, headers)
    viewer = api.as_user(tenant, ("notification_setting:portal:view",), user_id="5" * 32)
    assert api.client.get(BASE, headers=viewer).status_code == 200
    assert log_of(api, viewer, made["webhook"]["id"]) == []
    wid = made["webhook"]["id"]
    for method, path in [
        ("post", BASE),
        ("post", f"{BASE}/{wid}/test"),
        ("post", f"{BASE}/{wid}/rotate-secret"),
        ("post", f"{BASE}/{wid}/archive"),
    ]:
        body = {"name": "x", "url": URL, "events": ["audit.submitted"]}
        res = getattr(api.client, method)(path, json=body, headers=viewer)
        assert res.status_code == 403, path
    nobody = api.as_user(tenant, (), user_id="6" * 32)
    assert api.client.get(BASE, headers=nobody).status_code == 403


def test_without_a_key_webhooks_say_they_are_not_set_up(api, tenant_admin):
    _, headers = tenant_admin
    app = api.client.app
    vault = app.state.webhook_vault
    app.state.webhook_vault = None
    try:
        res = api.client.post(
            BASE, json={"name": "x", "url": URL, "events": ["audit.submitted"]}, headers=headers
        )
    finally:
        app.state.webhook_vault = vault
    assert res.status_code == 503 and res.json()["error"]["code"] == "webhooks_unavailable"


# Pieces.


def test_secret_data_is_removed_at_any_depth():
    data = {
        "audit_id": "a",
        "access_code": "123456",
        "code": "999",
        "location_code": "LDN",
        "answers": [{"question": "q", "api_key": "k", "nested": {"refresh_token": "t"}}],
        "third_party": {"sign_in_code": "1", "email": "x@example.test"},
    }
    assert clean(data) == {
        "audit_id": "a",
        "location_code": "LDN",
        "answers": [{"question": "q", "nested": {}}],
        "third_party": {"email": "x@example.test"},
    }


def test_a_sealed_secret_opens_only_for_its_own_webhook():
    vault = Vault(WEBHOOK_KEY)
    sealed = vault.seal("t" * 32, "w" * 32, "whsec_abc")
    assert vault.open("t" * 32, "w" * 32, sealed) == "whsec_abc"
    with pytest.raises(Exception):  # noqa: B017 the AEAD tag check fails for another webhook
        vault.open("t" * 32, "x" * 32, sealed)


def test_the_test_resolver_maps_names():
    assert asyncio.run(resolve("hooks.example.com", 443)) == ["93.184.216.34"]


def _self_signed(host: str, tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_file, key_file = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return cert_file, key_file


def test_the_pinned_connection_uses_the_checked_address_and_the_name_for_tls(tmp_path):
    """The connection goes to the address that passed the check, while TLS and the Host header
    use the webhook's host name (no second lookup a changed DNS answer could exploit)."""
    host = "hooks.example.com"
    cert_file, key_file = _self_signed(host, tmp_path)
    seen: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            seen.update(host=self.headers["Host"], body=self.rfile.read(length), path=self.path)
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    serving = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    serving.load_cert_chain(cert_file, key_file)
    server.socket = serving.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        trusting = ssl.create_default_context(cafile=str(cert_file))
        conn = _PinnedHTTPS(host, server.server_port, "127.0.0.1", trusting)
        conn.request("POST", "/getaudits?team=ops", body=b'{"a":1}', headers={})
        assert conn.getresponse().status == 204
        conn.close()
    finally:
        thread.join(timeout=5)
        server.server_close()
    assert seen == {
        "host": f"{host}:{server.server_port}",
        "body": b'{"a":1}',
        "path": "/getaudits?team=ops",
    }


# Schema.


def test_webhook_tables_are_tenant_isolated_and_never_deleted(migrated_db):
    a, b = new_id(), new_id()
    tables = ("webhooks", "webhook_deliveries", "webhook_attempts")
    with migrated_db.admin() as conn:
        for table in tables:
            row = conn.execute(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class c"
                " JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'notifications' AND c.relname = %s",
                (table,),
            ).fetchone()
            assert row == (True, True), table
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(b)))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "INSERT INTO notifications.webhooks (tenant_id, id, name, url, events, secret,"
                " secret_hint, owner_id) VALUES (%s, %s, 'x', 'https://x.test/', '{a}',"
                " %s, 'abcd', %s)",
                (a, new_id(), b"0" * 40, a),
            )
    for table in tables:
        with migrated_db.app() as conn, conn.transaction():
            conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(a)))
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql.SQL("DELETE FROM notifications.{}").format(sql.Identifier(table)))


def test_the_job_role_reads_only_what_it_needs(migrated_db):
    with migrated_db.admin() as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL ROLE notifications_job")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT payload FROM notifications.webhook_deliveries")
        conn.execute("ROLLBACK")
        conn.execute("BEGIN")
        conn.execute("SET LOCAL ROLE notifications_job")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT secret FROM notifications.webhooks")
        conn.execute("ROLLBACK")


def test_the_key_comes_from_64_hex_characters(monkeypatch):
    monkeypatch.setenv("GETAUDITS_WEBHOOK_KEY", WEBHOOK_KEY.hex())
    vault = Vault.from_env()
    assert vault is not None
    sealed = vault.seal("a" * 32, "b" * 32, "whsec_x")
    assert Vault(WEBHOOK_KEY).open("a" * 32, "b" * 32, sealed) == "whsec_x"
    monkeypatch.setenv("GETAUDITS_WEBHOOK_KEY", "ab" * 16)
    with pytest.raises(ValueError, match="32 bytes"):
        Vault.from_env()
    monkeypatch.delenv("GETAUDITS_WEBHOOK_KEY")
    assert Vault.from_env() is None
