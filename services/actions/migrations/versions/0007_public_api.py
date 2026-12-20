"""Public API v1 (feature 011 T8; FR-011-20, 21; plan A7).

- `external_reference`: optional text from the source system on an action raised through the API.
- `idempotency_records`: the first answer to a public create, kept 24 hours (plan A7).

Revision ID: 0007
Revises: 0006
"""

from alembic import op
from getaudits_shared.public_api import idempotency_table_sql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute(
        "ALTER TABLE actions.actions ADD COLUMN external_reference text"
        " CHECK (length(external_reference) BETWEEN 1 AND 200)"
    )
    op.execute(idempotency_table_sql("actions"))
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON actions.idempotency_records TO actions_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE actions_owner")
    op.execute("DROP TABLE actions.idempotency_records")
    op.execute("ALTER TABLE actions.actions DROP COLUMN external_reference")
    op.execute("RESET ROLE")
