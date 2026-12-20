"""Template requests (feature 008 T3; plan A4, FR-008-06, 07, 17, BR-008-03, 04).

`forms.template_requests` holds a tenant's "Build it for me" and "Request a template" requests,
each with a reference `REQ-` plus a 6 digit number counted per tenant in
`forms.request_counters`. Both tables have forced row-level security like every tenant table.
Requests are never deleted: support sets their status and reply.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
TABLES = {
    "template_requests": "SELECT, INSERT, UPDATE",
    "request_counters": "SELECT, INSERT, UPDATE",
}


def upgrade() -> None:
    op.execute("SET LOCAL ROLE forms_owner")
    op.execute(
        "CREATE TABLE forms.request_counters ("
        f" tenant_id {ID.format(col='tenant_id')} PRIMARY KEY,"
        " last integer NOT NULL CHECK (last >= 1))"
    )
    op.execute(
        "CREATE TABLE forms.template_requests ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')},"
        " number integer NOT NULL CHECK (number >= 1),"
        " kind text NOT NULL CHECK (kind IN ('build', 'template')),"
        " status text NOT NULL DEFAULT 'received'"
        "  CHECK (status IN ('received', 'in_progress', 'done', 'declined')),"
        " industry text CHECK (length(industry) <= 80),"
        " name text CHECK (length(name) <= 200),"
        " notes text NOT NULL CHECK (btrim(notes) <> '' AND length(notes) <= 2000),"
        " reply text CHECK (length(reply) <= 2000),"
        " file_name text CHECK (length(file_name) <= 255),"
        " content_type text,"
        " size integer CHECK (size BETWEEN 1 AND 10485760),"
        " storage_key text,"
        f" requested_by {ID.format(col='requested_by')},"
        " requester_name text NOT NULL,"
        " requester_email text,"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " UNIQUE (tenant_id, number),"
        " CHECK ((kind = 'build') = (storage_key IS NOT NULL)),"
        " CHECK (kind = 'build' OR (industry IS NOT NULL AND name IS NOT NULL)))"
    )
    op.execute(
        "CREATE INDEX template_requests_list ON forms.template_requests"
        " (tenant_id, created_at DESC)"
    )
    for table, privileges in TABLES.items():
        op.execute(f"ALTER TABLE forms.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE forms.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON forms.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
        op.execute(f"GRANT {privileges} ON forms.{table} TO forms_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE forms_owner")
    op.execute("DROP TABLE forms.template_requests")
    op.execute("DROP TABLE forms.request_counters")
    op.execute("RESET ROLE")
