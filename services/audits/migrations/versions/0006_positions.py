"""Positions at start and completion, and the original of a stamped photo (009 T15; plan A10).

Each position is `{latitude, longitude, accuracyMeters, capturedAt}` as the device reported it,
or null when governance has capture off or the person gave none where it is optional
(FR-009-19; AC-009-06). A photo stamped in the browser keeps its original as a second file on
the same attachment, so lists, counts, the gallery and reports show the stamped photo once.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

POSITION = (
    "jsonb CHECK ({col} IS NULL OR (jsonb_typeof({col}) = 'object'"
    " AND {col} ?& ARRAY['latitude', 'longitude', 'accuracyMeters']))"
)


def upgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute(
        "ALTER TABLE audits.audits"
        f" ADD COLUMN start_position {POSITION.format(col='start_position')},"
        f" ADD COLUMN submit_position {POSITION.format(col='submit_position')}"
    )
    op.execute(
        "ALTER TABLE audits.attachments"
        " ADD COLUMN original_key text,"
        " ADD COLUMN original_content_type text CHECK (length(original_content_type) <= 100),"
        " ADD COLUMN original_size integer CHECK (original_size BETWEEN 1 AND 10485760),"
        " ADD CONSTRAINT attachments_original_whole CHECK ("
        " (original_key IS NULL) = (original_content_type IS NULL)"
        " AND (original_key IS NULL) = (original_size IS NULL)),"
        " ADD CONSTRAINT attachments_original_photo CHECK (original_key IS NULL OR kind = 'photo')"
    )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE audits_owner")
    op.execute(
        "ALTER TABLE audits.attachments DROP CONSTRAINT attachments_original_photo,"
        " DROP CONSTRAINT attachments_original_whole, DROP COLUMN original_size,"
        " DROP COLUMN original_content_type, DROP COLUMN original_key"
    )
    op.execute("ALTER TABLE audits.audits DROP COLUMN submit_position, DROP COLUMN start_position")
    op.execute("RESET ROLE")
