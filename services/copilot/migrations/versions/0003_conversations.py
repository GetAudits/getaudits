"""Copilot conversations (feature 010 T7; FR-010-11, 12; plan A15).

A conversation belongs to one person and holds their questions and Copilot's answers, each
answer with the figures it used (tool, label, link to the page with the same filters). People
delete their own conversations, and a daily sweep removes those older than 90 days (T8); they
are not business records (spec Q7), so the app role may delete them.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
TABLES = ["conversations", "messages"]


def upgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    op.execute(
        "CREATE TABLE copilot.conversations ("
        " id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'),"
        " tenant_id text NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{32}$'),"
        " user_id text NOT NULL,"
        " title text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),"
        " created_at timestamptz NOT NULL,"
        " updated_at timestamptz NOT NULL,"
        " UNIQUE (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX conversations_by_person"
        " ON copilot.conversations (tenant_id, user_id, updated_at DESC)"
    )
    op.execute("CREATE INDEX conversations_by_age ON copilot.conversations (updated_at)")
    op.execute(
        "CREATE TABLE copilot.messages ("
        " id text PRIMARY KEY CHECK (id ~ '^[0-9a-f]{32}$'),"
        " tenant_id text NOT NULL,"
        " conversation_id text NOT NULL,"
        " role text NOT NULL CHECK (role IN ('user', 'assistant')),"
        " text text NOT NULL,"
        " figures jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(figures) = 'array'),"
        " status text NOT NULL DEFAULT 'answered'"
        "  CHECK (status IN ('answered', 'refused', 'failed')),"
        " created_at timestamptz NOT NULL,"
        " FOREIGN KEY (tenant_id, conversation_id)"
        "  REFERENCES copilot.conversations (tenant_id, id) ON DELETE CASCADE)"
    )
    op.execute(
        "CREATE INDEX messages_in_order ON copilot.messages (conversation_id, created_at, id)"
    )
    for table in TABLES:
        op.execute(f"ALTER TABLE copilot.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE copilot.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON copilot.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON copilot.{table} TO copilot_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE copilot_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE copilot.{table}")
    op.execute("RESET ROLE")
