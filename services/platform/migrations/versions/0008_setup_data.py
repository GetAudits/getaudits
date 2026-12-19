"""Departments, custom fields and the hierarchy path index (feature 002, T12; FR-002-30 to 32,
37 to 39, 44).

- departments: name unique in the tenant, a built-in icon key (plan A2), tags as labels like
  every other record (T12 log). Checklists follow in group 3 (plan A15).
- custom_fields: field name unique in the tenant, optional display name, type, options for the
  list types, default value, mandatory, show in app.
- A btree text_pattern_ops index on hierarchy_nodes (tenant_id, path) for subtree prefix
  matches (research R8).

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
STATUS = "smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2))"
STAMPS = (
    "created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()"
)
FIELD_TYPES = "'text', 'number', 'email', 'single_choice', 'multi_choice'"
NEW_TABLES = ["departments", "custom_fields"]


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.departments ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} REFERENCES platform.tenants (id),"
        " name text NOT NULL CHECK (btrim(name) <> ''),"
        " icon text NOT NULL DEFAULT 'building',"
        " tags text[] NOT NULL DEFAULT '{}',"
        f" status {STATUS}, {STAMPS},"
        " UNIQUE (tenant_id, id), UNIQUE (tenant_id, name))"
    )
    op.execute(
        "CREATE TABLE platform.custom_fields ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} REFERENCES platform.tenants (id),"
        " field_name text NOT NULL CHECK (btrim(field_name) <> ''),"
        " display_name text,"
        f" field_type text NOT NULL CHECK (field_type IN ({FIELD_TYPES})),"
        " options jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(options) = 'array'),"
        " default_value text,"
        " mandatory boolean NOT NULL DEFAULT false,"
        " show_in_app boolean NOT NULL DEFAULT true,"
        f" status {STATUS}, {STAMPS},"
        " UNIQUE (tenant_id, id), UNIQUE (tenant_id, field_name))"
    )
    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON platform.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON platform.{table} TO platform_app")
    op.execute("CREATE INDEX departments_tags_gin ON platform.departments USING gin (tags)")
    op.execute(
        "CREATE INDEX hierarchy_nodes_path_prefix"
        " ON platform.hierarchy_nodes (tenant_id, path text_pattern_ops)"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP INDEX platform.hierarchy_nodes_path_prefix")
    op.execute("DROP TABLE platform.custom_fields")
    op.execute("DROP TABLE platform.departments")
    op.execute("RESET ROLE")
