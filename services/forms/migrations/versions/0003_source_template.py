"""Record the library template a checklist was made from (feature 008 T2; plan A2, FR-008-12).

`source_template_id` and `source_template_version` name the shipped template and version a
checklist was copied from; both are empty for checklists made any other way. A later template
version never changes a checklist already made (FR-008-16).

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE forms.checklists"
        " ADD COLUMN source_template_id text"
        " CHECK (source_template_id ~ '^[a-z0-9]+(-[a-z0-9]+)*$'"
        " AND length(source_template_id) <= 80),"
        " ADD COLUMN source_template_version integer CHECK (source_template_version >= 1),"
        " ADD CONSTRAINT checklists_source_template_pair CHECK"
        " ((source_template_id IS NULL) = (source_template_version IS NULL))"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE forms.checklists DROP CONSTRAINT checklists_source_template_pair,"
        " DROP COLUMN source_template_version, DROP COLUMN source_template_id"
    )
