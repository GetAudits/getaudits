"""Saved views of the audits list (feature 006 T4; 006 plan A23; FR-006-29).

Revision ID: 0002
Revises: 0001
"""

from alembic import op
from getaudits_shared import saved_views

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in saved_views.upgrade_sql("audits", "audits_owner", "audits_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in saved_views.downgrade_sql("audits", "audits_owner"):
        op.execute(statement)
