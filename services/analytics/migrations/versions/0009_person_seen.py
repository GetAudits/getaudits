"""The person seen on an audit, an analytics filter (feature 009 T21; FR-009-26).

Revision ID: 0009
Revises: 0008
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "ALTER TABLE analytics.audit_facts"
        " ADD COLUMN person_seen_id char(32) CHECK (person_seen_id ~ '^[0-9a-f]{32}$'),"
        " ADD COLUMN person_seen_name text CHECK (length(person_seen_name) <= 100)"
    )
    op.execute(
        "CREATE INDEX audit_facts_person_seen ON analytics.audit_facts"
        " (tenant_id, person_seen_id) WHERE person_seen_id IS NOT NULL"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("DROP INDEX analytics.audit_facts_person_seen")
    op.execute(
        "ALTER TABLE analytics.audit_facts DROP COLUMN person_seen_name, DROP COLUMN person_seen_id"
    )
    op.execute("RESET ROLE")
