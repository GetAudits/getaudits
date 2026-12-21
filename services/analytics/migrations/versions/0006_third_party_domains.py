"""Third party organisations on action facts (009 T11; FR-009-15; plan A9).

`action.changed` lists each assignee with a person id or, for a third party, an email address.
The Contracts tab groups actions by the email domain of their third party assignees, so each
action fact keeps those domains, lower case. Rows copied before this revision hold none until
the next change or an actions backfill (`backfill.py --phase actions`) sends a snapshot.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute(
        "ALTER TABLE analytics.action_facts ADD COLUMN third_party_domains text[] NOT NULL"
        " DEFAULT '{}' CHECK (cardinality(third_party_domains) <= 50"
        " AND array_position(third_party_domains, NULL) IS NULL)"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE analytics_owner")
    op.execute("ALTER TABLE analytics.action_facts DROP COLUMN third_party_domains")
    op.execute("RESET ROLE")
