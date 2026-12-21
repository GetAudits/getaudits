"""Media schema: roles, the gallery index and the inbox (feature 009 T8; FR-009-09 to 13; plan
A2, A7).

The index is built from `media.added` and `media.removed` events of audits and actions (spec
Q3); this service never reads their schemas or buckets. Companies, locations, checklists,
departments, tags and people live in other services, so their ids here are checked
32-character ids without a database link (ADR-002). The table forces row-level security on
`app.tenant_id`.

Nothing is deleted (constitution Article 4): a removed file keeps its row with `removed_at` set
and leaves the gallery, and `event_at` keeps the newest event applied, so an older event that
arrives late (queues do not keep order) never brings a removed file back or rolls its facets
back.

Revision ID: 0001
Revises:
"""

from alembic import op
from getaudits_shared import outbox

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
IDS = (
    "text[] NOT NULL DEFAULT '{{}}' CHECK (cardinality({col}) <= 500"
    " AND array_to_string({col}, ',') ~ '^([0-9a-f]{{32}}(,[0-9a-f]{{32}})*)?$')"
)
SETTING = "current_setting('app.tenant_id', true)"


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def _text(col: str, most: int) -> str:
    return f"text CHECK (length({col}) <= {most})"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'media_owner') THEN
            CREATE ROLE media_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'media_app') THEN
            CREATE ROLE media_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE media_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE media_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'media_owner', 'MEMBER') THEN
            EXECUTE format('GRANT media_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA media TO media_owner")
    op.execute("REVOKE ALL ON SCHEMA media FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA media TO media_app")
    op.execute("SET LOCAL ROLE media_owner")
    # One file of an audit answer or of action evidence (plan A7). `id` is the owner's file id.
    # A row first seen as removed (its removal overtook its addition) has only its keys, so the
    # file's own fields are required only while it is in the gallery.
    op.execute(
        "CREATE TABLE media.items ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        " source text NOT NULL CHECK (source IN ('audit', 'action')),"
        f" record_id {_id('record_id')},"
        " blob_key text CHECK (length(blob_key) <= 512),"
        " kind text CHECK (kind IN ('photo', 'video', 'document')),"
        f" content_type {_text('content_type', 200)},"
        f" file_name {_text('file_name', 300)},"
        " size bigint CHECK (size >= 0),"
        f" captured_by {_opt('captured_by')},"
        f" captured_by_name {_text('captured_by_name', 200)},"
        " captured_at timestamptz,"
        f" question_id {_opt('question_id')},"
        f" question_text {_text('question_text', 2000)},"
        f" answer {_text('answer', 2000)},"
        f" comment {_text('comment', 4000)},"
        " failed boolean NOT NULL DEFAULT false,"
        " has_comment boolean NOT NULL DEFAULT false,"
        f" record_title {_text('record_title', 400)},"
        f" report_no {_text('report_no', 64)},"
        " percentage numeric(6, 2) CHECK (percentage >= 0 AND percentage <= 100),"
        " action_status text CHECK (action_status IN"
        " ('open', 'in_progress', 'submitted', 'rejected', 'closed')),"
        f" company_id {_opt('company_id')},"
        f" company_name {_text('company_name', 200)},"
        f" location_id {_opt('location_id')},"
        f" location_name {_text('location_name', 200)},"
        f" time_zone {_text('time_zone', 64)},"
        f" checklist_id {_opt('checklist_id')},"
        f" checklist_name {_text('checklist_name', 200)},"
        f" department_ids {IDS.format(col='department_ids')},"
        f" tag_ids {IDS.format(col='tag_ids')},"
        f" audit_id {_opt('audit_id')},"
        " audit_date date,"
        f" auditor_id {_opt('auditor_id')},"
        f" auditor_name {_text('auditor_name', 200)},"
        " submitted_at timestamptz,"
        " event_at timestamptz NOT NULL,"
        " removed_at timestamptz,"
        " PRIMARY KEY (tenant_id, id),"
        " CHECK (removed_at IS NOT NULL OR (kind IS NOT NULL AND content_type IS NOT NULL"
        " AND file_name IS NOT NULL AND captured_at IS NOT NULL)))"
    )
    op.execute(
        "CREATE INDEX items_gallery ON media.items (tenant_id, captured_at DESC, id)"
        " WHERE removed_at IS NULL"
    )
    op.execute("CREATE INDEX items_record ON media.items (tenant_id, source, record_id)")
    op.execute("ALTER TABLE media.items ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE media.items FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON media.items "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON media.items TO media_app")
    op.execute("RESET ROLE")
    # Events in (media.added, media.removed) through the inbox; media reports send none yet.
    for statement in outbox.upgrade_sql("media", "media_owner", "media_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql("media", "media_owner", "media_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE media_owner")
    op.execute("DROP TABLE media.items")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA media FROM media_app, media_owner")
