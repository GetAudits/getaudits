"""Support commands (feature 002 T6; FR-002-12, 13; plan A12)."""

import pytest
from getaudits_platform import support
from getaudits_shared.ids import new_id
from psycopg import sql


@pytest.fixture(scope="module")
def world(seed_factory):
    return seed_factory()


def _rows(db, tenant_id: str, query: str, params: tuple = ()):
    with db.admin() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
        return conn.execute(query, params).fetchall()


def _support_log(db, tenant_id: str):
    return _rows(
        db,
        tenant_id,
        "SELECT action, entity_type, user_id, request_id, before, after"
        " FROM platform.activity_log WHERE request_id = 'support' AND tenant_id = %s"
        " ORDER BY at, id",
        (tenant_id,),
    )


def test_seats_sets_changes_and_clears_a_limit(migrated_db, world):
    tenant = world["a"]
    support.set_seats(migrated_db.admin_url, tenant["code"], "FULL", 5)
    support.set_seats(migrated_db.admin_url, tenant["code"], "FULL", 7)
    support.set_seats(migrated_db.admin_url, tenant["code"], "FULL", None)
    tid = tenant["tenant_id"]
    # The admin connection is a superuser, which row-level security does not limit.
    seats = "SELECT seats FROM platform.licence_seats WHERE tenant_id = %s"
    # No limit is a NULL limit; the row stays (Article 4).
    assert _rows(migrated_db, tid, seats, (tid,)) == [(None,)]
    log = [r for r in _support_log(migrated_db, tid) if r[0] == "set_seats"]
    assert [(r[4], r[5]) for r in log] == [
        ({"licenceType": "FULL", "seats": None}, {"licenceType": "FULL", "seats": 5}),
        ({"licenceType": "FULL", "seats": 5}, {"licenceType": "FULL", "seats": 7}),
        ({"licenceType": "FULL", "seats": 7}, {"licenceType": "FULL", "seats": None}),
    ]
    assert all(r[2] is None and r[3] == "support" for r in log)


def test_seats_refuses_bad_input(migrated_db, world):
    with pytest.raises(support.SupportError):
        support.set_seats(migrated_db.admin_url, world["a"]["code"], "GOLD", 1)
    with pytest.raises(support.SupportError):
        support.set_seats(migrated_db.admin_url, world["a"]["code"], "FULL", -1)
    with pytest.raises(support.SupportError):
        support.set_seats(migrated_db.admin_url, f"NO{new_id()[:6]}", "FULL", 1)


def test_transfer_owner_moves_the_owner_and_logs_once(migrated_db, world):
    tenant = world["b"]
    tid = tenant["tenant_id"]
    old, new = tenant["users"]["owner"]["id"], tenant["users"]["admin"]["id"]
    support.transfer_owner(migrated_db.admin_url, tenant["code"], "admin.b@example.test")
    owners = _rows(
        migrated_db,
        tid,
        "SELECT u.id, r.name FROM platform.users u"
        " JOIN platform.user_roles ur ON ur.user_id = u.id"
        " JOIN platform.roles r ON r.id = ur.role_id WHERE u.id IN (%s, %s) AND u.is_owner",
        (old, new),
    )
    assert owners == [(new, "Owner")]
    former = _rows(
        migrated_db,
        tid,
        "SELECT r.name FROM platform.user_roles ur JOIN platform.roles r ON r.id = ur.role_id"
        " WHERE ur.user_id = %s",
        (old,),
    )
    assert former == [("Admin",)]
    log = [r for r in _support_log(migrated_db, tid) if r[0] == "transfer_owner"]
    assert len(log) == 1
    assert log[0][4] == {"ownerUserId": old}
    assert log[0][5] == {"ownerUserId": new}


def test_transfer_owner_needs_an_active_full_user(migrated_db, world):
    with pytest.raises(support.SupportError):
        support.transfer_owner(migrated_db.admin_url, world["a"]["code"], "auditor.a@example.test")
    with pytest.raises(support.SupportError):
        support.transfer_owner(migrated_db.admin_url, world["a"]["code"], "nobody@example.test")


def test_main_reports_a_missing_database_url(monkeypatch, capsys):
    monkeypatch.delenv("GETAUDITS_SUPPORT_DATABASE_URL", raising=False)
    assert support.main(["seats", "--tenant", "X", "--tier", "FULL", "--seats", "1"]) == 2


def test_support_resets_an_only_owners_lost_phone(migrated_db, seed_factory):
    """031 (runbook, A lost phone): cleared, signed out, and logged with who checked."""
    from fastapi.testclient import TestClient
    from getaudits_platform.migrate_app import create_migrate_app

    tenant = seed_factory()["a"]
    tid, owner = tenant["tenant_id"], tenant["users"]["owner"]["id"]
    with migrated_db.admin() as conn:
        email = conn.execute(
            "UPDATE platform.users SET second_step_at = now() WHERE id = %s RETURNING email",
            (owner,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO platform.user_sessions (id, tenant_id, user_id, origin_jti, device)"
            " VALUES (%s, %s, %s, %s, 'Safari on iPhone')",
            (new_id(), tid, owner, new_id()),
        )
    client = TestClient(
        create_migrate_app(database_url=migrated_db.admin_url, app_password="unused-here")
    )
    event = {"action": "reset-second-step", "tenant": tenant["code"], "email": email}
    assert client.post("/events", json=event).status_code == 400
    wrong = {**event, "email": "nobody@example.test", "by": "Sam"}
    assert client.post("/events", json=wrong).status_code == 400
    r = client.post("/events", json={**event, "by": "Sam"})
    assert (r.status_code, r.json()) == (200, {"status": "ok", "sessions_ended": 1})
    assert _rows(
        migrated_db, tid, "SELECT second_step_at FROM platform.users WHERE id = %s", (owner,)
    ) == [(None,)]
    logged = _support_log(migrated_db, tid)[-1]
    assert logged[0] == "reset_second_step" and logged[5]["checked_by"] == "Sam"
