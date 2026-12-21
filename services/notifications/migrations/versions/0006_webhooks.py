"""Webhooks (feature 009 T25; FR-009-31, FR-009-32; BR-009-06; AC-009-09; plan A15).

A webhook posts chosen events to an https address. Its secret is stored encrypted (AES-GCM with
a key from Secrets Manager); the plain secret is shown once, when made or rotated. Each event a
webhook takes becomes one delivery (unique per webhook and event), tried by the webhook sweeper
until it succeeds or 24 hours pass; every try is kept as an attempt for the delivery log.
`notifications.tenants_with_webhook_work(now)` lists the tenants with a delivery due, as the
other sweepers' functions do: tenant ids only, run as `notifications_job`, reading only the
columns it needs. Nothing is deleted: webhooks are archived.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
FUNCTION = "notifications.tenants_with_webhook_work(timestamptz)"
TABLES = ("webhooks", "webhook_deliveries", "webhook_attempts")
FEATURES = "'audits', 'actions', 'schedules', 'reports'"


def _delivery_features(listed: str) -> None:
    """The notification delivery log's features; a paused webhook's notice is `webhooks`."""
    op.execute("ALTER TABLE notifications.deliveries DROP CONSTRAINT deliveries_feature_check")
    op.execute(
        "ALTER TABLE notifications.deliveries ADD CONSTRAINT deliveries_feature_check"
        f" CHECK (feature IN ({listed}))"
    )


def _tenant_table(table: str) -> None:
    op.execute(f"ALTER TABLE notifications.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE notifications.{table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON notifications.{table} "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )


def upgrade() -> None:
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(
        "CREATE TABLE notifications.webhooks ("
        f" tenant_id {ID.format(col='tenant_id')},"
        f" id {ID.format(col='id')},"
        " name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),"
        " url text NOT NULL CHECK (url ~ '^https://' AND length(url) <= 2000),"
        " events text[] NOT NULL CHECK (cardinality(events) BETWEEN 1 AND 50),"
        # 1 active, 2 paused (by a person or after 20 failures in a row), 3 archived.
        " status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2, 3)),"
        " paused_reason text CHECK (paused_reason IN ('person', 'failures')),"
        " secret bytea NOT NULL CHECK (length(secret) BETWEEN 28 AND 200),"
        " secret_hint text NOT NULL CHECK (length(secret_hint) <= 8),"
        " consecutive_failures integer NOT NULL DEFAULT 0 CHECK (consecutive_failures >= 0),"
        f" owner_id {ID.format(col='owner_id')},"
        " owner_name text NOT NULL DEFAULT '' CHECK (length(owner_name) <= 200),"
        " revision integer NOT NULL DEFAULT 1,"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE TABLE notifications.webhook_deliveries ("
        f" tenant_id {ID.format(col='tenant_id')},"
        f" id {ID.format(col='id')},"
        f" webhook_id {ID.format(col='webhook_id')},"
        f" event_id {ID.format(col='event_id')},"
        " event_kind text NOT NULL CHECK (length(event_kind) BETWEEN 1 AND 100),"
        " payload jsonb NOT NULL,"
        " test boolean NOT NULL DEFAULT false,"
        " state text NOT NULL DEFAULT 'pending'"
        "  CHECK (state IN ('pending', 'delivered', 'given_up')),"
        " attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),"
        " next_attempt_at timestamptz,"
        " last_status_code integer,"
        " created_at timestamptz NOT NULL,"
        " finished_at timestamptz,"
        " PRIMARY KEY (tenant_id, id),"
        " UNIQUE (tenant_id, webhook_id, event_id),"
        " FOREIGN KEY (tenant_id, webhook_id) REFERENCES notifications.webhooks (tenant_id, id),"
        " CHECK ((state = 'pending') = (next_attempt_at IS NOT NULL)))"
    )
    op.execute(
        "CREATE INDEX webhook_deliveries_due ON notifications.webhook_deliveries"
        " (next_attempt_at) WHERE state = 'pending'"
    )
    op.execute(
        "CREATE TABLE notifications.webhook_attempts ("
        f" tenant_id {ID.format(col='tenant_id')},"
        f" id {ID.format(col='id')},"
        f" delivery_id {ID.format(col='delivery_id')},"
        f" webhook_id {ID.format(col='webhook_id')},"
        " attempt integer NOT NULL CHECK (attempt >= 1),"
        " at timestamptz NOT NULL,"
        " status_code integer CHECK (status_code BETWEEN 100 AND 599),"
        " duration_ms integer NOT NULL CHECK (duration_ms >= 0),"
        " error text CHECK (length(error) <= 300),"
        " PRIMARY KEY (tenant_id, id),"
        " FOREIGN KEY (tenant_id, delivery_id)"
        "  REFERENCES notifications.webhook_deliveries (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX webhook_attempts_log ON notifications.webhook_attempts"
        " (tenant_id, webhook_id, at DESC)"
    )
    for table in TABLES:
        _tenant_table(table)
    op.execute("GRANT SELECT, INSERT, UPDATE ON notifications.webhooks TO notifications_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON notifications.webhook_deliveries TO notifications_app"
    )
    op.execute("GRANT SELECT, INSERT ON notifications.webhook_attempts TO notifications_app")
    _delivery_features(FEATURES + ", 'webhooks'")

    # The sweeper's tenant list: only these columns, every tenant, read only.
    op.execute(
        "GRANT SELECT (tenant_id, state, next_attempt_at)"
        " ON notifications.webhook_deliveries TO notifications_job"
    )
    op.execute(
        "CREATE POLICY webhook_job_lists_tenants ON notifications.webhook_deliveries"
        " FOR SELECT TO notifications_job USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION notifications.tenants_with_webhook_work(p_now timestamptz)
          RETURNS SETOF char(32)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT DISTINCT d.tenant_id FROM notifications.webhook_deliveries d
          WHERE d.state = 'pending' AND d.next_attempt_at <= p_now
          ORDER BY 1
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO notifications_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA notifications TO notifications_job")
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO notifications_job")
    op.execute("REVOKE CREATE ON SCHEMA notifications FROM notifications_job")


def downgrade() -> None:
    op.execute(f"ALTER FUNCTION {FUNCTION} OWNER TO notifications_owner")
    op.execute("SET LOCAL ROLE notifications_owner")
    op.execute(f"DROP FUNCTION {FUNCTION}")
    op.execute("DROP POLICY webhook_job_lists_tenants ON notifications.webhook_deliveries")
    op.execute(
        "REVOKE SELECT (tenant_id, state, next_attempt_at)"
        " ON notifications.webhook_deliveries FROM notifications_job"
    )
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE notifications.{table}")
    # Notices of paused webhooks keep their rows under the closest feature, notifications.
    op.execute("UPDATE notifications.deliveries SET feature = 'reports' WHERE feature = 'webhooks'")
    _delivery_features(FEATURES)
    op.execute("RESET ROLE")
