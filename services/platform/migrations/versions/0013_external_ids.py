"""External ids, key names in the activity log, idempotency records (feature 011 T4; FR-011-03,
09, 16 to 19; plan A7, A10).

- `external_id` on locations, users and departments: the customer's own id, up to 100 visible
  characters other than "/", unique in the tenant where set. The public API upserts by it.
- `activity_log.user_name`: an API key acts as itself (FR-011-03); its rows carry the key id in
  `user_id`, which is not a user, so the name "API key: <name>" is stored with the row.
- `idempotency_records`: the first answer to a public create, kept 24 hours (plan A7).

Revision ID: 0013
Revises: 0012
"""

from alembic import op
from getaudits_shared.public_api import idempotency_table_sql

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

TABLES = ("locations", "users", "departments")
# Visible ASCII without "/", so an id fits in one path segment (`/v1/locations/{externalId}`).
EXTERNAL_ID = "varchar(100) CHECK (external_id ~ '^[\\x21-\\x2e\\x30-\\x7e]{1,100}$')"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for table in TABLES:
        op.execute(f"ALTER TABLE platform.{table} ADD COLUMN external_id {EXTERNAL_ID}")
        op.execute(
            f"CREATE UNIQUE INDEX {table}_external_id_unique"
            f" ON platform.{table} (tenant_id, external_id) WHERE external_id IS NOT NULL"
        )
    op.execute(
        "ALTER TABLE platform.activity_log"
        " ADD COLUMN user_name text CHECK (length(user_name) <= 200)"
    )
    op.execute(idempotency_table_sql("platform"))
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON platform.idempotency_records TO platform_app"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TABLE platform.idempotency_records")
    op.execute("ALTER TABLE platform.activity_log DROP COLUMN user_name")
    for table in reversed(TABLES):
        op.execute(f"DROP INDEX platform.{table}_external_id_unique")
        op.execute(f"ALTER TABLE platform.{table} DROP COLUMN external_id")
    op.execute("RESET ROLE")
