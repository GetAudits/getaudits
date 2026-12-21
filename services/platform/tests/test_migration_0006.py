"""Migration 0006 (feature 002 T1): user fields, invited status, one active Owner per tenant,
licence seats, and the Owner system role and policy."""

import psycopg
import pytest
from alembic import command
from getaudits_shared.ids import new_id
from psycopg import sql

NEW_USER_COLUMNS = {
    "first_name",
    "last_name",
    "mobile_country_code",
    "reports_to_user_id",
    "licence_expires_at",
    "last_active_at",
    "is_owner",
    "responsible_location_ids",
}


def _as_tenant(conn, tenant: str) -> None:
    conn.execute(sql.SQL("SET app.tenant_id = {}").format(sql.Literal(tenant)))


def _add_user(conn, tenant: str, *, status: int = 1, is_owner: bool = False) -> str:
    uid = new_id()
    conn.execute(
        "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type, status,"
        " is_owner) VALUES (%s, %s, %s, 'U', 'FULL', %s, %s)",
        (uid, tenant, f"sub-{uid}", status, is_owner),
    )
    return uid


def test_users_have_the_new_columns(migrated_db):
    with migrated_db.admin() as conn:
        cols = {
            r[0]
            for r in conn.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = 'platform' AND table_name = 'users'"
            )
        }
    assert cols >= NEW_USER_COLUMNS


def test_invited_status_is_allowed_and_others_are_not(migrated_db, tenant_factory):
    tenant = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        _add_user(conn, tenant, status=3)
        with pytest.raises(psycopg.errors.CheckViolation):
            _add_user(conn, tenant, status=4)


def test_only_one_active_owner_per_tenant(migrated_db):
    tenant = migrated_db.make_tenant()
    other = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        _add_user(conn, tenant, is_owner=True)
        _add_user(conn, tenant, is_owner=True, status=2)  # an archived owner does not count
        with pytest.raises(psycopg.errors.UniqueViolation):
            _add_user(conn, tenant, is_owner=True)
        _as_tenant(conn, other)
        _add_user(conn, other, is_owner=True)  # another tenant has its own owner


def test_reports_to_must_be_a_user_of_the_same_tenant(migrated_db):
    tenant = migrated_db.make_tenant()
    other = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, other)
        foreign = _add_user(conn, other)
        _as_tenant(conn, tenant)
        boss = _add_user(conn, tenant)
        uid = _add_user(conn, tenant)
        conn.execute("UPDATE platform.users SET reports_to_user_id = %s WHERE id = %s", (boss, uid))
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute(
                "UPDATE platform.users SET reports_to_user_id = %s WHERE id = %s", (foreign, uid)
            )


def test_licence_seats_hold_one_row_per_tier(migrated_db):
    tenant = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        conn.execute(
            "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
            " VALUES (%s, 'FULL', 5)",
            (tenant,),
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
                " VALUES (%s, 'FULL', 6)",
                (tenant,),
            )
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
                " VALUES (%s, 'LITE', -1)",
                (tenant,),
            )


def test_app_role_sets_licence_seats_and_never_deletes_them(migrated_db):
    """009 T18 (migration 0016): confirmed payments set seat limits, so the app adds and changes
    them; a NULL limit means no limit, and nothing is deleted (Article 4)."""
    tenant = migrated_db.make_tenant()
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant)))
        conn.execute(
            "INSERT INTO platform.licence_seats (tenant_id, licence_type, seats)"
            " VALUES (%s, 'FULL', 1)",
            (tenant,),
        )
        conn.execute("UPDATE platform.licence_seats SET seats = NULL")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("DELETE FROM platform.licence_seats")


def test_new_tenants_get_an_owner_role_and_policy(migrated_db):
    tenant = migrated_db.make_tenant()
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        row = conn.execute(
            "SELECT r.licence_type, r.is_system, p.licence_type, p.is_system"
            " FROM platform.roles r JOIN platform.role_policies rp ON rp.role_id = r.id"
            " JOIN platform.policies p ON p.id = rp.policy_id"
            " WHERE r.tenant_id = %s AND r.name = 'Owner' AND p.name = 'Owner'",
            (tenant,),
        ).fetchall()
    assert row == [("FULL", True, "FULL", True)]


def test_demo_seed_has_one_owner_holding_the_owner_role(migrated_db, seeded):
    tenant = seeded["a"]["tenant_id"]
    with migrated_db.admin() as conn:
        _as_tenant(conn, tenant)
        owners = conn.execute(
            "SELECT u.id, r.name FROM platform.users u"
            " JOIN platform.user_roles ur ON ur.user_id = u.id"
            " JOIN platform.roles r ON r.id = ur.role_id"
            " WHERE u.tenant_id = %s AND u.is_owner",
            (tenant,),
        ).fetchall()
    assert owners == [(seeded["a"]["users"]["owner"]["id"], "Owner")]


def test_upgrade_gives_existing_tenants_an_owner(empty_db, make_alembic_config):
    """A tenant created before 0006 gets the Owner role and its earliest active admin becomes
    the Owner; downgrade removes both again."""
    cfg = make_alembic_config(empty_db.admin_url)
    command.upgrade(cfg, "0005")
    tenant = empty_db.make_tenant()
    with empty_db.admin() as conn:
        _as_tenant(conn, tenant)
        admin_role = conn.execute(
            "SELECT id FROM platform.roles WHERE tenant_id = %s AND name = 'Admin'", (tenant,)
        ).fetchone()[0]
        users = []
        for name in ("first", "second"):
            uid = new_id()
            conn.execute(
                "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type,"
                " created_at) VALUES (%s, %s, %s, %s, 'FULL', now() + %s * interval '1 second')",
                (uid, tenant, f"sub-{uid}", name, len(users)),
            )
            conn.execute(
                "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
                (tenant, uid, admin_role),
            )
            users.append(uid)

    command.upgrade(cfg, "head")
    with empty_db.admin() as conn:
        _as_tenant(conn, tenant)
        owners = conn.execute(
            "SELECT u.id, r.name FROM platform.users u"
            " JOIN platform.user_roles ur ON ur.user_id = u.id"
            " JOIN platform.roles r ON r.id = ur.role_id WHERE u.is_owner"
        ).fetchall()
    assert owners == [(users[0], "Owner")]

    command.downgrade(cfg, "0005")
    with empty_db.admin() as conn:
        _as_tenant(conn, tenant)
        names = {r[0] for r in conn.execute("SELECT name FROM platform.roles")}
        roles_of_first = conn.execute(
            "SELECT r.name FROM platform.user_roles ur JOIN platform.roles r ON r.id = ur.role_id"
            " WHERE ur.user_id = %s",
            (users[0],),
        ).fetchall()
    assert "Owner" not in names
    assert roles_of_first == [("Admin",)]
