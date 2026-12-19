"""Associations (feature 002 T19; FR-002-40 to 43; plan A19).

An association ties checklists (by id, by department or by tag id) to locations and custom fields,
optionally within one company. Checklists belong to the forms service, so their ids, department
ids and tags are stored without a foreign key (plan A15); the company has a composite tenant
foreign key like every other reference. Names are unique in the tenant ignoring case and the
spaces at the ends; the API adds a number to a taken name (FR-002-42).

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
IDS = (
    "text[] NOT NULL DEFAULT '{{}}'"
    " CHECK (array_to_string({col}, ',') ~ '^([0-9a-f]{{32}}(,|$))*$')"
)
STATUS = "smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2))"
STAMPS = (
    "created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()"
)


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.associations ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} REFERENCES platform.tenants (id),"
        " name text NOT NULL CHECK (btrim(name) <> ''),"
        " applies_to text NOT NULL DEFAULT 'all'"
        " CHECK (applies_to IN ('locations', 'custom_fields', 'all')),"
        f" checklist_ids {IDS.format(col='checklist_ids')},"
        f" checklist_department_ids {IDS.format(col='checklist_department_ids')},"
        f" checklist_tag_ids {IDS.format(col='checklist_tag_ids')},"
        " company_id char(32),"
        f" location_ids {IDS.format(col='location_ids')},"
        f" custom_field_ids {IDS.format(col='custom_field_ids')},"
        f" status {STATUS}, {STAMPS},"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, company_id) REFERENCES platform.companies (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX associations_name_unique"
        " ON platform.associations (tenant_id, lower(btrim(name)))"
    )
    for column in ("checklist_ids", "location_ids", "custom_field_ids"):
        op.execute(
            f"CREATE INDEX associations_{column}_gin ON platform.associations USING gin ({column})"
        )
    op.execute("ALTER TABLE platform.associations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.associations FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.associations "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.associations TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TABLE platform.associations")
    op.execute("RESET ROLE")
