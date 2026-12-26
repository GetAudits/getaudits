"""Who is signed in (feature 031 T1; FR-031-01, 05, 06; plan Data).

`user_sessions` holds one row for each sign-in, found by the `origin_jti` Cognito puts in every
token of that sign-in. A session is ended by a date, never deleted. It keeps a plain device name and
a country, not the network address or the browser's full description (Article 10).

`governance_settings.session_max_hours` is how long a session may last whatever the activity; 0
leaves only the sign-in service's own 30 days.

Revision ID: 0024
Revises: 0023
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
HEX = "~ '^[0-9a-f]{32}$'"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        f"""CREATE TABLE platform.user_sessions (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          user_id char(32) NOT NULL,
          origin_jti text NOT NULL CHECK (length(origin_jti) BETWEEN 1 AND 128),
          device text NOT NULL CHECK (length(device) BETWEEN 1 AND 80),
          country char(2) CHECK (country ~ '^[A-Z]{{2}}$'),
          started_at timestamptz NOT NULL DEFAULT now(),
          last_seen_at timestamptz NOT NULL DEFAULT now(),
          ended_at timestamptz,
          ended_by char(32),
          end_reason text CHECK (end_reason IN ('signed_out', 'ended')),
          CHECK ((ended_at IS NULL) = (end_reason IS NULL)),
          UNIQUE (tenant_id, id),
          UNIQUE (tenant_id, origin_jti),
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id),
          FOREIGN KEY (tenant_id, ended_by) REFERENCES platform.users (tenant_id, id))"""
    )
    op.execute(
        "CREATE INDEX user_sessions_by_user ON platform.user_sessions (tenant_id, user_id)"
        " WHERE ended_at IS NULL"
    )
    op.execute(
        "CREATE INDEX user_sessions_by_activity ON platform.user_sessions"
        " (tenant_id, last_seen_at DESC)"
    )
    op.execute("ALTER TABLE platform.user_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.user_sessions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.user_sessions"
        f" USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("REVOKE DELETE ON platform.user_sessions FROM platform_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.user_sessions TO platform_app")
    op.execute(
        "ALTER TABLE platform.governance_settings"
        " ADD COLUMN session_max_hours smallint NOT NULL DEFAULT 0"
        " CHECK (session_max_hours IN (0, 12, 24, 168))"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("ALTER TABLE platform.governance_settings DROP COLUMN session_max_hours")
    op.execute("DROP TABLE platform.user_sessions")
    op.execute("RESET ROLE")
