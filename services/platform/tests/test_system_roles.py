import psycopg
import pytest
from getaudits_shared.ids import new_id


def as_owner(db, tenant):
    conn = db.admin()
    conn.execute(f"SET app.tenant_id = '{tenant}'")
    return conn


def test_seed_creates_root_and_three_system_roles_with_policies(migrated_db, tenants):
    with as_owner(migrated_db, tenants[0]) as conn:
        node = conn.execute(
            "SELECT name, code, path FROM platform.hierarchy_nodes WHERE tenant_id = %s",
            (tenants[0],),
        ).fetchall()
        roles = conn.execute(
            "SELECT r.name, r.licence_type, r.is_system, p.name, p.is_system, p.policy_payload"
            " FROM platform.roles r"
            " JOIN platform.role_policies rp ON rp.role_id = r.id"
            " JOIN platform.policies p ON p.id = rp.policy_id"
            " WHERE r.tenant_id = %s ORDER BY r.name",
            (tenants[0],),
        ).fetchall()
    assert node == [("Global Root", "GLOBAL", "/")]
    assert roles == [
        ("Admin", "FULL", True, "Admin", True, None),
        ("Auditor", "LITE", True, "Auditor", True, None),
        ("Guest", "GUEST", True, "Guest", True, None),
        ("Owner", "FULL", True, "Owner", True, None),
    ]


@pytest.mark.parametrize("table", ["roles", "policies"])
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE platform.{t} SET description = 'changed' WHERE is_system",
        "UPDATE platform.{t} SET status = 2 WHERE is_system",
        "DELETE FROM platform.{t} WHERE is_system",
    ],
)
def test_system_rows_cannot_be_edited_or_deleted(migrated_db, tenants, table, statement):
    with (
        as_owner(migrated_db, tenants[0]) as conn,
        pytest.raises(psycopg.errors.IntegrityConstraintViolation, match="system rows"),
    ):
        conn.execute(statement.format(t=table))


def test_custom_roles_stay_editable(migrated_db, tenants):
    tenant = tenants[0]
    role = new_id()
    with migrated_db.app() as conn:
        conn.execute(f"SET LOCAL app.tenant_id = '{tenant}'")
        conn.execute(
            "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
            " VALUES (%s, %s, 'Custom', 'LITE')",
            (role, tenant),
        )
        conn.execute("UPDATE platform.roles SET description = 'ok' WHERE id = %s", (role,))
        conn.commit()


def test_status_and_tier_checks(migrated_db, tenants):
    tenant = tenants[0]
    with migrated_db.app() as conn:
        conn.execute(f"SET LOCAL app.tenant_id = '{tenant}'")
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO platform.companies (id, tenant_id, name, code, status)"
                " VALUES (%s, %s, 'X', 'X', 3)",
                (new_id(), tenant),
            )
    with migrated_db.app() as conn:
        conn.execute(f"SET LOCAL app.tenant_id = '{tenant}'")
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
                " VALUES (%s, %s, 'Bad', 'GOLD')",
                (new_id(), tenant),
            )
