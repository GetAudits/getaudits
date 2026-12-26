"""Change many at once (feature 032 T1; FR-032-03, 05, 07, 08; plan Data).

`bulk_changes` is one change someone checked, and perhaps applied and undid. `bulk_change_items` has
a row for each record with the fields that change, before and after, so undo knows what to put back
and can tell when somebody has edited the record since. Rows are never deleted.

Revision ID: 0026
Revises: 0025
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
HEX = "~ '^[0-9a-f]{32}$'"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        f"""CREATE TABLE platform.bulk_changes (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          kind text NOT NULL CHECK (kind IN ('location', 'user')),
          change jsonb NOT NULL,
          created_by char(32) NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          applied_at timestamptz,
          undone_at timestamptz,
          undone_by char(32),
          CHECK (undone_at IS NULL OR applied_at IS NOT NULL),
          CHECK (undone_at IS NULL OR undone_by IS NOT NULL),
          UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, created_by) REFERENCES platform.users (tenant_id, id),
          FOREIGN KEY (tenant_id, undone_by) REFERENCES platform.users (tenant_id, id))"""
    )
    op.execute(
        "CREATE INDEX bulk_changes_applied ON platform.bulk_changes (tenant_id, applied_at DESC)"
        " WHERE applied_at IS NOT NULL"
    )
    op.execute(
        f"""CREATE TABLE platform.bulk_change_items (
          tenant_id char(32) NOT NULL,
          change_id char(32) NOT NULL,
          entity_id char(32) NOT NULL CHECK (entity_id {HEX}),
          name text NOT NULL,
          before jsonb NOT NULL,
          after jsonb NOT NULL,
          state text NOT NULL CHECK (state IN
            ('ready', 'same', 'refused', 'changed', 'skipped', 'undone', 'kept')),
          reason text,
          PRIMARY KEY (tenant_id, change_id, entity_id),
          FOREIGN KEY (tenant_id, change_id) REFERENCES platform.bulk_changes (tenant_id, id))"""
    )
    for table in ("bulk_changes", "bulk_change_items"):
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON platform.{table}"
            f" USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"REVOKE DELETE ON platform.{table} FROM platform_app")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON platform.{table} TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TABLE platform.bulk_change_items")
    op.execute("DROP TABLE platform.bulk_changes")
    op.execute("RESET ROLE")
