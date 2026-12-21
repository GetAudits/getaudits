"""Audit trail (feature 009 T16; FR-009-21; AC-009-07; plan A11).

`platform.audit_trail` keeps one row per activity log row of every service, keyed by tenant,
module and the log row's id, so a repeat delivery or the backfill never stores a row twice. Rows
are only added (Article 4): updates, deletes and truncation are refused as for the activity log.
The platform's own log feeds it through a trigger (`getaudits_shared.trail`), which also copies
the rows already logged; the module services' rows arrive as `activity.recorded` events, applied
once each through `platform.inbox` (the shared consumer's table).

Revision ID: 0015
Revises: 0014
"""

from alembic import op
from getaudits_shared import trail

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
HEX = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
POLICY = f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.audit_trail ("
        f" tenant_id {HEX.format(col='tenant_id')} NOT NULL REFERENCES platform.tenants (id),"
        " module text NOT NULL CHECK (module ~ '^[a-z][a-z_]{0,30}$'),"
        f" id {HEX.format(col='id')} NOT NULL,"
        " at timestamptz NOT NULL,"
        f" user_id {HEX.format(col='user_id')},"
        " user_name text CHECK (length(user_name) <= 200),"
        " record_type text NOT NULL CHECK (length(record_type) BETWEEN 1 AND 100),"
        " record_id text NOT NULL CHECK (length(record_id) BETWEEN 1 AND 64),"
        " reference text CHECK (length(reference) <= 200),"
        " action text NOT NULL CHECK (length(action) BETWEEN 1 AND 100),"
        " summary jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(summary) = 'array'),"
        " stored_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, module, id))"
    )
    op.execute("CREATE INDEX audit_trail_newest ON platform.audit_trail (tenant_id, at DESC, id)")
    op.execute(
        "CREATE INDEX audit_trail_user ON platform.audit_trail (tenant_id, user_id, at DESC)"
    )
    op.execute(
        "CREATE INDEX audit_trail_record ON platform.audit_trail"
        " (tenant_id, module, record_type, at DESC)"
    )
    op.execute(
        "CREATE TABLE platform.inbox ("
        f" tenant_id {HEX.format(col='tenant_id')} NOT NULL,"
        f" event_id {HEX.format(col='event_id')} NOT NULL,"
        " kind text NOT NULL,"
        " received_at timestamptz NOT NULL,"
        " PRIMARY KEY (tenant_id, event_id))"
    )
    for table in ("audit_trail", "inbox"):
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON platform.{table} {POLICY}")
        op.execute(f"GRANT SELECT, INSERT ON platform.{table} TO platform_app")
    op.execute(
        "CREATE TRIGGER audit_trail_append_only BEFORE UPDATE OR DELETE ON platform.audit_trail"
        " FOR EACH ROW EXECUTE FUNCTION platform.reject_activity_log_change()"
    )
    op.execute(
        "CREATE TRIGGER audit_trail_no_truncate BEFORE TRUNCATE ON platform.audit_trail"
        " FOR EACH STATEMENT EXECUTE FUNCTION platform.reject_activity_log_change()"
    )
    for statement in trail.platform_upgrade_sql():
        op.execute(statement)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for statement in trail.platform_downgrade_sql():
        op.execute(statement)
    op.execute("DROP TABLE platform.inbox")
    op.execute("DROP TABLE platform.audit_trail")
    op.execute("RESET ROLE")
