"""Links to choose a new password (feature 034 T1; FR-034-03, 08; AC-034-10, 11; plan Data).

`password_resets` holds one row for each link sent. Only a keyed hash of the link's secret is kept,
so a copy of the table opens nothing. A link is marked used, never deleted.

Asking for a link and trying one that does not work are counted by address with the other sign-in
limits (0022), as a kind of their own.

Revision ID: 0028
Revises: 0027
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
HEX = "~ '^[0-9a-f]{32}$'"


def _kinds(kinds: str) -> None:
    op.execute("ALTER TABLE platform.sign_in_failures DROP CONSTRAINT sign_in_failures_kind_check")
    op.execute(
        "ALTER TABLE platform.sign_in_failures ADD CONSTRAINT sign_in_failures_kind_check"
        f" CHECK (kind IN ({kinds}))"
    )


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        f"""CREATE TABLE platform.password_resets (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          user_id char(32) NOT NULL,
          secret_hash char(64) NOT NULL UNIQUE CHECK (secret_hash ~ '^[0-9a-f]{{64}}$'),
          requested_at timestamptz NOT NULL DEFAULT now(),
          ends_at timestamptz NOT NULL,
          used_at timestamptz,
          UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))"""
    )
    op.execute(
        "CREATE INDEX password_resets_by_user ON platform.password_resets"
        " (tenant_id, user_id, requested_at DESC)"
    )
    op.execute("ALTER TABLE platform.password_resets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.password_resets FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.password_resets"
        f" USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("REVOKE DELETE ON platform.password_resets FROM platform_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.password_resets TO platform_app")
    _kinds("'password', 'code', 'address', 'reset'")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DELETE FROM platform.sign_in_failures WHERE kind = 'reset'")
    _kinds("'password', 'code', 'address'")
    op.execute("DROP TABLE platform.password_resets")
    op.execute("RESET ROLE")
