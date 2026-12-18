"""Forced row-level security on every tenant table, and the runtime role's grants.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "hierarchy_types",
    "hierarchy_nodes",
    "companies",
    "locations",
    "users",
    "roles",
    "policies",
    "user_roles",
    "role_policies",
    "code_counters",
    "activity_log",
]
SETTING = "current_setting('app.tenant_id', true)"
GRANTS = {
    "tenants": "SELECT",
    "hierarchy_types": "SELECT, INSERT, UPDATE",
    "hierarchy_nodes": "SELECT, INSERT, UPDATE",
    "companies": "SELECT, INSERT, UPDATE",
    "locations": "SELECT, INSERT, UPDATE",
    "users": "SELECT, INSERT, UPDATE",
    "roles": "SELECT, INSERT, UPDATE",
    "policies": "SELECT, INSERT, UPDATE",
    "user_roles": "SELECT, INSERT, DELETE",
    "role_policies": "SELECT, INSERT, DELETE",
    "code_counters": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
}


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    # With the setting unset, current_setting(..., true) is null or empty and no row matches.
    op.execute("ALTER TABLE platform.tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.tenants FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON platform.tenants "
        f"USING (id = {SETTING}) WITH CHECK (id = {SETTING})"
    )
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON platform.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON platform.{table} TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for table in GRANTS:
        op.execute(f"REVOKE ALL ON platform.{table} FROM platform_app")
    for table in ["tenants", *TENANT_TABLES]:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON platform.{table}")
        op.execute(f"ALTER TABLE platform.{table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} DISABLE ROW LEVEL SECURITY")
    op.execute("RESET ROLE")
