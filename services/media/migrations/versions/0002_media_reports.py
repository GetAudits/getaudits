"""Media reports and the activity log (feature 009 T9; FR-009-12; AC-009-05; plan A8).

A media report is a PDF of up to 200 chosen gallery items, built by the media consumer from a
`media.report_requested` event. Its status is queued, then ready (with the stored file) or
failed; it can be downloaded for 30 days from when it was asked for (the bucket's lifecycle rule
removes the file then; the row stays, constitution Article 4). Reports and the activity log are
never deleted, and the log is append only.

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
TABLES = ["reports", "activity_log"]


def upgrade() -> None:
    op.execute("SET LOCAL ROLE media_owner")
    op.execute(
        "CREATE TABLE media.reports ("
        f" tenant_id {ID.format(col='tenant_id')},"
        f" id {ID.format(col='id')},"
        " title text NOT NULL CHECK (btrim(title) <> '' AND length(title) <= 120),"
        " item_ids text[] NOT NULL CHECK (cardinality(item_ids) BETWEEN 1 AND 200"
        " AND array_to_string(item_ids, ',') ~ '^[0-9a-f]{32}(,[0-9a-f]{32})*$'"
        " AND array_position(item_ids, NULL) IS NULL),"
        # The filters the gallery showed, as label and value pairs for the cover page.
        " filters jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(filters) = 'array'"
        " AND jsonb_array_length(filters) <= 30),"
        " status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'ready', 'failed')),"
        " storage_key text CHECK (length(storage_key) <= 512),"
        " size bigint CHECK (size >= 0),"
        " pages integer CHECK (pages >= 0),"
        " item_count integer CHECK (item_count BETWEEN 0 AND 200),"
        " error text CHECK (length(error) <= 500),"
        f" created_by {OPT_ID.format(col='created_by')},"
        " created_by_name text CHECK (length(created_by_name) <= 200),"
        " created_at timestamptz NOT NULL,"
        " finished_at timestamptz,"
        " expires_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, id),"
        " CHECK ((status = 'ready') = (storage_key IS NOT NULL)),"
        " CHECK ((status = 'queued') = (finished_at IS NULL)))"
    )
    op.execute(
        "CREATE INDEX reports_by_person ON media.reports (tenant_id, created_by, created_at DESC)"
    )
    op.execute(
        "CREATE TABLE media.activity_log ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')},"
        f" user_id {OPT_ID.format(col='user_id')},"
        " user_name text,"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity ON media.activity_log (tenant_id, entity_type, entity_id)"
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE media.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE media.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON media.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    # CodeAnt on #409: array_to_string skips NULL entries, so the id checks
    # from 0001 also refuse them here.
    for col in ("department_ids", "tag_ids"):
        op.execute(
            f"ALTER TABLE media.items ADD CONSTRAINT items_{col}_no_null"
            f" CHECK (array_position({col}, NULL) IS NULL)"
        )
    op.execute("GRANT SELECT, INSERT, UPDATE ON media.reports TO media_app")
    op.execute("GRANT SELECT, INSERT ON media.activity_log TO media_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE media_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE media.{table}")
    for col in ("department_ids", "tag_ids"):
        op.execute(f"ALTER TABLE media.items DROP CONSTRAINT items_{col}_no_null")
    op.execute("RESET ROLE")
