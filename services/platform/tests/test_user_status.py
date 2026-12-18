"""Invited, expired and last active users on every request (feature 002 T2; FR-002-07, 11, 15;
AC-002-03, AC-002-05; plan A6, A7)."""

from getaudits_shared.ids import new_id
from psycopg import sql


def _add_user(db, tenant_id: str, *, status: int = 1, expires: str | None = None) -> str:
    sub = f"status-{new_id()}"
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        conn.execute(
            "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type, status,"
            " licence_expires_at) VALUES (%s, %s, %s, 'U', 'LITE', %s, %s::timestamptz)",
            (new_id(), tenant_id, sub, status, expires),
        )
    return sub


def _user(db, tenant_id: str, sub: str):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        return conn.execute(
            "SELECT id, status, last_active_at FROM platform.users WHERE auth_subject = %s", (sub,)
        ).fetchone()


def _activity(db, tenant_id: str, user_id: str):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        return conn.execute(
            "SELECT action, before, after FROM platform.activity_log"
            " WHERE entity_type = 'user' AND entity_id = %s",
            (user_id,),
        ).fetchall()


def test_first_request_of_an_invited_user_activates_them(api, migrated_db, seeded):
    tenant = seeded["a"]["tenant_id"]
    sub = _add_user(migrated_db, tenant, status=3)
    r = api.client.get("/api/platform/me", headers=api.headers(sub, tenant))
    assert r.status_code == 200, r.text
    uid, status, last_active = _user(migrated_db, tenant, sub)
    assert status == 1
    assert last_active is not None
    assert _activity(migrated_db, tenant, uid) == [
        ("activate", {"status": 3}, {"status": 1}),
    ]


def test_expired_licence_is_refused_on_every_endpoint(api, migrated_db, seeded):
    tenant = seeded["a"]["tenant_id"]
    sub = _add_user(migrated_db, tenant, expires="2020-01-01T00:00:00Z")
    for url in ("/api/platform/me", "/api/platform/companies"):
        r = api.client.get(url, headers=api.headers(sub, tenant))
        assert r.status_code == 403, url
        assert r.json()["error"]["code"] == "licence_expired"


def test_future_expiry_is_allowed(api, migrated_db, seeded):
    tenant = seeded["a"]["tenant_id"]
    sub = _add_user(migrated_db, tenant, expires="2999-01-01T00:00:00Z")
    r = api.client.get("/api/platform/me", headers=api.headers(sub, tenant))
    assert r.status_code == 200, r.text


def test_last_active_is_written_at_most_every_five_minutes(api, migrated_db, seeded):
    tenant = seeded["a"]["tenant_id"]
    sub = _add_user(migrated_db, tenant)
    api.client.get("/api/platform/me", headers=api.headers(sub, tenant))
    first = _user(migrated_db, tenant, sub)[2]
    api.client.get("/api/platform/me", headers=api.headers(sub, tenant))
    assert _user(migrated_db, tenant, sub)[2] == first
