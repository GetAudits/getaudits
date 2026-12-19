"""Managed tags (feature 002, T12; FR-002-33 to 36; plan A13 as changed in the T12 log).

- tag_categories and tags: a tag belongs to one category; names unique within it. Category
  names hold no ":" so a label splits back into category and tag without doubt.
- Records (locations, users, hierarchy nodes) keep their tags as text labels:
  "<category>: <tag>", or "<tag>" alone in the "Uncategorised" category. The data migration
  fills the catalogue from the labels already on records; the records themselves do not change.
  Renaming a tag or category rewrites the labels (T13), so the catalogue and records stay equal.
- GIN indexes on the three tag arrays for tag-based selections (research R8).

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
STATUS = "smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2))"
STAMPS = (
    "created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()"
)
TAGGED = ["locations", "users", "hierarchy_nodes"]
NEW_TABLES = ["tag_categories", "tags"]

# Every distinct label of each tenant, split at the first ": " (A13). Runs as the table owner
# with FORCE lifted for this transaction only, so it can read every tenant.
FILL_CATALOGUE = """
DO $$
DECLARE
  v_tenant char(32);
BEGIN
  FOR v_tenant IN SELECT id FROM platform.tenants LOOP
    EXECUTE format('SET LOCAL app.tenant_id = %L', v_tenant);
    CREATE TEMP TABLE IF NOT EXISTS labels (category text, name text) ON COMMIT DROP;
    TRUNCATE labels;
    INSERT INTO labels (category, name)
      SELECT DISTINCT
        CASE WHEN label ~ '^[^:]+: .+' THEN btrim(split_part(label, ': ', 1))
             ELSE 'Uncategorised' END,
        CASE WHEN label ~ '^[^:]+: .+' THEN substr(label, strpos(label, ': ') + 2)
             ELSE label END
      FROM (
        SELECT unnest(tags) AS label FROM platform.locations WHERE tenant_id = v_tenant
        UNION SELECT unnest(tags) FROM platform.users WHERE tenant_id = v_tenant
        UNION SELECT unnest(tags) FROM platform.hierarchy_nodes WHERE tenant_id = v_tenant
      ) found
      WHERE btrim(label) <> '';
    INSERT INTO platform.tag_categories (id, tenant_id, name)
      SELECT replace(gen_random_uuid()::text, '-', ''), v_tenant, category
      FROM (SELECT DISTINCT category FROM labels) c
      ON CONFLICT DO NOTHING;
    INSERT INTO platform.tags (id, tenant_id, category_id, name)
      SELECT replace(gen_random_uuid()::text, '-', ''), v_tenant, c.id, l.name
      FROM labels l JOIN platform.tag_categories c
        ON c.tenant_id = v_tenant AND c.name = l.category
      ON CONFLICT DO NOTHING;
  END LOOP;
END $$;
"""

READ_FOR_FILL = ["tenants", *TAGGED, *NEW_TABLES]


def _force(on: bool) -> None:
    verb = "FORCE" if on else "NO FORCE"
    for table in READ_FOR_FILL:
        op.execute(f"ALTER TABLE platform.{table} {verb} ROW LEVEL SECURITY")


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.tag_categories ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} REFERENCES platform.tenants (id),"
        " name text NOT NULL CHECK (btrim(name) <> '' AND position(':' in name) = 0),"
        f" status {STATUS}, {STAMPS},"
        " UNIQUE (tenant_id, id), UNIQUE (tenant_id, name))"
    )
    op.execute(
        "CREATE TABLE platform.tags ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} REFERENCES platform.tenants (id),"
        " category_id char(32) NOT NULL,"
        " name text NOT NULL CHECK (btrim(name) <> ''),"
        f" status {STATUS}, {STAMPS},"
        " UNIQUE (tenant_id, id), UNIQUE (tenant_id, category_id, name),"
        " FOREIGN KEY (tenant_id, category_id) REFERENCES platform.tag_categories (tenant_id, id))"
    )
    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON platform.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON platform.{table} TO platform_app")
    for table in TAGGED:
        op.execute(f"CREATE INDEX {table}_tags_gin ON platform.{table} USING gin (tags)")
    _force(False)
    op.execute(FILL_CATALOGUE)
    _force(True)
    op.execute("RESET ROLE")


def downgrade() -> None:
    # Records keep their labels, so nothing is lost by dropping the catalogue.
    op.execute("SET LOCAL ROLE platform_owner")
    for table in TAGGED:
        op.execute(f"DROP INDEX platform.{table}_tags_gin")
    op.execute("DROP TABLE platform.tags")
    op.execute("DROP TABLE platform.tag_categories")
    op.execute("RESET ROLE")
