"""Document conversions (feature 010 T6; FR-010-08, 09; AC-010-03; plan A8).

One row per Convert document request: who asked, the files the browser uploads (key, name, type,
size; never their content), when they expire (24 hours after the request) and when the service
deleted them. The files live in the private uploads bucket, never in the database, and are never
attached to a checklist. Rows are kept as the record that a conversion happened.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute(
        "CREATE TABLE copilot.conversions ("
        " id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'),"
        " tenant_id text NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " user_id text NOT NULL,"
        " files jsonb NOT NULL CHECK (jsonb_typeof(files) = 'array'),"
        " status text NOT NULL DEFAULT 'waiting'"
        "  CHECK (status IN ('waiting', 'converted', 'failed')),"
        " created_at timestamptz NOT NULL,"
        " expires_at timestamptz NOT NULL,"
        " finished_at timestamptz,"
        " files_deleted_at timestamptz,"
        " CHECK (expires_at > created_at),"
        " CHECK ((status = 'waiting') = (finished_at IS NULL)))"
    )
    op.execute(
        "CREATE INDEX conversions_files_due ON copilot.conversions (expires_at)"
        " WHERE files_deleted_at IS NULL"
    )
    op.execute("ALTER TABLE copilot.conversions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE copilot.conversions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON copilot.conversions "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON copilot.conversions TO copilot_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute("DROP TABLE copilot.conversions")
    op.execute("RESET ROLE")
