"""People seen and group audits (feature 009 T21; FR-009-25 to 28; plan A13).

`people_seen` is the tenant's list of people (not users) an audit can record as observed;
`group_audits` is a named, ordered set of 2 to 10 checklists started together at a location.
Both archive and restore, never delete (Article 4). The checklists of a group are an ordered
array on its row, so an edit replaces the order without deleting rows.

An audit gains the person seen (id and the name at the time) and, when it was started with a
group, the group (id and name) and a group reference shared by the audits of one start.

Revision ID: 0008
Revises: 0007
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
IDS = "char(32)[] NOT NULL DEFAULT '{{}}' CHECK (array_position({col}, NULL) IS NULL)"
POLICY = (
    "USING (tenant_id = current_setting('app.tenant_id', true))"
    " WITH CHECK (tenant_id = current_setting('app.tenant_id', true))"
)


def upgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute(
        "CREATE TABLE audits.people_seen ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} NOT NULL,"
        " name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 100),"
        " reference text NOT NULL DEFAULT '' CHECK (length(reference) <= 50),"
        " role text NOT NULL DEFAULT '' CHECK (length(role) <= 100),"
        f" location_ids {IDS.format(col='location_ids')},"
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " created_at timestamptz NOT NULL, created_by char(32) NOT NULL,"
        " updated_at timestamptz NOT NULL, updated_by char(32) NOT NULL,"
        " UNIQUE (tenant_id, id))"
    )
    op.execute("CREATE INDEX people_seen_name ON audits.people_seen (tenant_id, lower(name), id)")
    op.execute(
        "CREATE TABLE audits.group_audits ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} NOT NULL,"
        " name text NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 100),"
        " checklist_ids char(32)[] NOT NULL"
        " CHECK (cardinality(checklist_ids) BETWEEN 2 AND 10"
        " AND array_position(checklist_ids, NULL) IS NULL),"
        f" location_ids {IDS.format(col='location_ids')},"
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),"
        " created_at timestamptz NOT NULL, created_by char(32) NOT NULL,"
        " updated_at timestamptz NOT NULL, updated_by char(32) NOT NULL,"
        " UNIQUE (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX group_audits_name ON audits.group_audits (tenant_id, lower(name))"
        " WHERE status = 1"
    )
    for table in ("people_seen", "group_audits"):
        op.execute(f"ALTER TABLE audits.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE audits.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON audits.{table} TO audits_app {POLICY}")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ON audits.{table} TO audits_app")
    op.execute(
        "ALTER TABLE audits.audits"
        " ADD COLUMN person_seen_id char(32),"
        " ADD COLUMN person_seen_name text CHECK (length(person_seen_name) <= 100),"
        " ADD COLUMN group_id char(32),"
        " ADD COLUMN group_name text CHECK (length(group_name) <= 100),"
        f" ADD COLUMN group_ref {ID.format(col='group_ref')},"
        " ADD CONSTRAINT audits_person_seen FOREIGN KEY (tenant_id, person_seen_id)"
        " REFERENCES audits.people_seen (tenant_id, id),"
        " ADD CONSTRAINT audits_group FOREIGN KEY (tenant_id, group_id)"
        " REFERENCES audits.group_audits (tenant_id, id),"
        " ADD CONSTRAINT audits_person_seen_whole CHECK"
        " ((person_seen_id IS NULL) = (person_seen_name IS NULL)),"
        " ADD CONSTRAINT audits_group_whole CHECK"
        " ((group_id IS NULL) = (group_ref IS NULL) AND (group_id IS NULL) = (group_name IS NULL))"
    )
    op.execute(
        "CREATE INDEX audits_group_ref ON audits.audits (tenant_id, group_ref)"
        " WHERE group_ref IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX audits_person_seen ON audits.audits (tenant_id, person_seen_id)"
        " WHERE person_seen_id IS NOT NULL"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute("DROP INDEX audits.audits_person_seen")
    op.execute("DROP INDEX audits.audits_group_ref")
    op.execute(
        "ALTER TABLE audits.audits DROP CONSTRAINT audits_group_whole,"
        " DROP CONSTRAINT audits_person_seen_whole, DROP CONSTRAINT audits_group,"
        " DROP CONSTRAINT audits_person_seen, DROP COLUMN group_ref, DROP COLUMN group_name,"
        " DROP COLUMN group_id, DROP COLUMN person_seen_name, DROP COLUMN person_seen_id"
    )
    op.execute("DROP TABLE audits.group_audits")
    op.execute("DROP TABLE audits.people_seen")
    op.execute("RESET ROLE")
