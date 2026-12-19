"""Forms schema: roles, checklists, versions, favourites, activity log (feature 003 T5).

Tenants live in the platform service, so `tenant_id` here is a checked 32-character id without a
database link (ADR-002, 002 plan A15). Every table forces row-level security on
`app.tenant_id`; `forms_app` has no DELETE anywhere (constitution Article 4). A trigger freezes
published versions (003 plan A7).

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
STATUS = "smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2))"
STAMPS = (
    "created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()"
)
SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["checklists", "checklist_versions", "favourites", "activity_log"]
GRANTS = {
    "checklists": "SELECT, INSERT, UPDATE",
    "checklist_versions": "SELECT, INSERT, UPDATE",
    "favourites": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
}


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'forms_owner') THEN
            CREATE ROLE forms_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'forms_app') THEN
            CREATE ROLE forms_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE forms_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE forms_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'forms_owner', 'MEMBER') THEN
            EXECUTE format('GRANT forms_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA forms TO forms_owner")
    op.execute("REVOKE ALL ON SCHEMA forms FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA forms TO forms_app")
    op.execute("SET LOCAL ROLE forms_owner")

    op.execute(
        "CREATE TABLE forms.checklists ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " name text NOT NULL CHECK (btrim(name) <> '' AND length(name) <= 200),"
        " description text NOT NULL DEFAULT '' CHECK (length(description) <= 2000),"
        " tag_ids text[] NOT NULL DEFAULT '{}',"
        " department_ids text[] NOT NULL DEFAULT '{}',"
        f" owner_user_id {_id('owner_user_id')},"
        " owner_name text NOT NULL,"
        f" status {STATUS},"
        " in_use boolean NOT NULL DEFAULT false,"
        f" published_version_id {_opt('published_version_id')},"
        f" draft_version_id {_opt('draft_version_id')},"
        f" created_by {_id('created_by')}, updated_by {_id('updated_by')}, {STAMPS},"
        " UNIQUE (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX checklists_active_name ON forms.checklists"
        " (tenant_id, lower(name)) WHERE status = 1"
    )
    op.execute("CREATE INDEX checklists_list ON forms.checklists (tenant_id, status, updated_at)")
    op.execute("CREATE INDEX checklists_departments ON forms.checklists USING gin (department_ids)")
    op.execute("CREATE INDEX checklists_tags ON forms.checklists USING gin (tag_ids)")

    op.execute(
        "CREATE TABLE forms.checklist_versions ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        " checklist_id char(32) NOT NULL,"
        " number integer CHECK (number > 0),"
        " state smallint NOT NULL DEFAULT 1 CHECK (state IN (1, 2)),"
        " revision integer NOT NULL DEFAULT 1,"
        " content jsonb NOT NULL,"
        " question_count integer NOT NULL DEFAULT 0,"
        " section_count integer NOT NULL DEFAULT 0,"
        " max_score numeric(12, 2) NOT NULL DEFAULT 0,"
        " published_at timestamptz,"
        f" published_by {_opt('published_by')},"
        " published_by_name text,"
        f" {STAMPS},"
        " CHECK ((state = 2) = (number IS NOT NULL)),"
        " UNIQUE (tenant_id, id), UNIQUE (tenant_id, checklist_id, number),"
        " FOREIGN KEY (tenant_id, checklist_id) REFERENCES forms.checklists (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX checklist_versions_checklist"
        " ON forms.checklist_versions (tenant_id, checklist_id, state)"
    )
    # Published content is the record audits point at: it never changes (plan A7).
    op.execute(
        """
        CREATE FUNCTION forms.freeze_published() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.state = 2 AND (
            NEW.content IS DISTINCT FROM OLD.content
            OR NEW.number IS DISTINCT FROM OLD.number
            OR NEW.state IS DISTINCT FROM OLD.state
            OR NEW.checklist_id IS DISTINCT FROM OLD.checklist_id
          ) THEN
            RAISE EXCEPTION 'published checklist versions cannot change';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER freeze_published BEFORE UPDATE ON forms.checklist_versions"
        " FOR EACH ROW EXECUTE FUNCTION forms.freeze_published()"
    )

    op.execute(
        "CREATE TABLE forms.favourites ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_id('user_id')},"
        " name text NOT NULL CHECK (btrim(name) <> '' AND length(name) <= 100),"
        " field_type text NOT NULL,"
        " settings jsonb NOT NULL,"
        f" status {STATUS}, {STAMPS},"
        " UNIQUE (tenant_id, id))"
    )
    op.execute("CREATE INDEX favourites_user ON forms.favourites (tenant_id, user_id, status)")

    op.execute(
        "CREATE TABLE forms.activity_log ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_opt('user_id')},"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity ON forms.activity_log (tenant_id, entity_type, entity_id)"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE forms.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE forms.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON forms.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON forms.{table} TO forms_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE forms_owner")
    for table in ["activity_log", "favourites", "checklist_versions", "checklists"]:
        op.execute(f"DROP TABLE forms.{table}")
    op.execute("DROP FUNCTION forms.freeze_published()")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA forms FROM forms_app, forms_owner")
