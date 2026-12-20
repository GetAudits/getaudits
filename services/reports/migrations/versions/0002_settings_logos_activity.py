"""Report settings and logo uploads, and the activity log (feature 006 T21; plan A14).

- `settings.archived`: a checklist's own settings are removed by archiving them (nothing is
  deleted, constitution Article 4); the checklist then uses the tenant's settings again.
  `updated_by` names who changed them last.
- `logos.state`: an upload is `pending` until the service has checked its first bytes, then
  `stored`; a refused or archived upload is `removed`. `file_name` and `created_by` are kept.
- `reports.submitted_at`: the submission a PDF belongs to. A settings change makes a new PDF
  of the same submission, so a shared link to an older one opens the newest (plan A17).
- `activity_log`: who changed report settings and logos, append only.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE reports_owner")
    op.execute(
        "ALTER TABLE reports.settings ADD COLUMN archived boolean NOT NULL DEFAULT false,"
        f" ADD COLUMN updated_by {OPT_ID.format(col='updated_by')}"
    )
    op.execute(
        "ALTER TABLE reports.logos"
        " ADD COLUMN state text NOT NULL DEFAULT 'pending'"
        " CHECK (state IN ('pending', 'stored', 'removed')),"
        " ADD COLUMN file_name text NOT NULL DEFAULT ''"
        " CHECK (length(file_name) <= 255),"
        f" ADD COLUMN created_by {OPT_ID.format(col='created_by')}"
    )
    op.execute("ALTER TABLE reports.reports ADD COLUMN submitted_at timestamptz")
    op.execute(
        "CREATE TABLE reports.activity_log ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')},"
        f" user_id {OPT_ID.format(col='user_id')},"
        " user_name text,"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON reports.activity_log (tenant_id, entity_type, entity_id)"
    )
    op.execute("ALTER TABLE reports.activity_log ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE reports.activity_log FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON reports.activity_log "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT ON reports.activity_log TO reports_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE reports_owner")
    op.execute("DROP TABLE reports.activity_log")
    op.execute("ALTER TABLE reports.reports DROP COLUMN submitted_at")
    op.execute(
        "ALTER TABLE reports.logos DROP COLUMN state, DROP COLUMN file_name, DROP COLUMN created_by"
    )
    op.execute("ALTER TABLE reports.settings DROP COLUMN archived, DROP COLUMN updated_by")
    op.execute("RESET ROLE")
