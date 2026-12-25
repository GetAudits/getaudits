# ruff: noqa: S608  (constant pieces of SQL are joined here; every value is a parameter)
"""Help requests and the staff console (feature 027 T1; FR-027-01 to 13; plan Parts).

Tenant tables, with forced row-level security like any other:

- `help_requests` and `help_messages`: what a customer's people ask, and the answers.
- `staff_members` and `staff_log`: who at GetAudits may open the staff pages, and what they did.
  They belong to GetAudits' own tenant.
- `staff_notes`: what staff write for each other about a customer. They also belong to GetAudits'
  own tenant, so no customer's request can ever read one.

`announcements` belongs to no tenant: everyone may read it. Its write policy accepts only a request
from the tenant that has staff, so a fault in a customer route could not write one.

Staff lists span tenants, which `platform_app` cannot read. Three narrow functions do that, owned by
`platform_staff`, a role without login that may read only the columns they return. Each first
checks that the caller is an active member of staff in the tenant the request belongs to.
Anything about one customer is read and written in an ordinary transaction for that tenant.

Nothing is deleted (Article 4).

Revision ID: 0023
Revises: 0022
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
HEX = "~ '^[0-9a-f]{32}$'"
TABLES = ("help_requests", "help_messages", "staff_members", "staff_log", "staff_notes")

# Columns `platform_staff` may read across tenants, and no others.
READS = {
    "tenants": "id, name, code, status, created_at",
    "users": "id, tenant_id, name, email, status, licence_type, is_owner, last_active_at",
    "tenant_plans": "tenant_id, plan_code, cycle, expires_at, source, payment_state",
    "licence_seats": "tenant_id, licence_type, seats",
    "help_requests": "id, tenant_id, number, user_id, kind, title, urgent, status, assignee_id,"
    " created_at, updated_at, answered_at, closed_at",
    "staff_members": "user_id, tenant_id, status",
}

# True when the caller, in the tenant the request set, is active staff there.
IS_STAFF = f"""EXISTS (
    SELECT 1 FROM platform.staff_members m
    JOIN platform.users me ON me.tenant_id = m.tenant_id AND me.id = m.user_id
    WHERE m.user_id = p_staff AND m.tenant_id = {SETTING} AND m.status = 1 AND me.status <> 2)"""

# True in the one tenant that has staff: row-level security shows a tenant only its own members.
HAS_STAFF = "EXISTS (SELECT 1 FROM platform.staff_members WHERE status = 1)"

FUNCTIONS = {
    "staff_customers(char)": f"""
        CREATE FUNCTION platform.staff_customers(p_staff char(32))
          RETURNS TABLE (id char(32), name text, code text, status smallint,
            created_at timestamptz, plan_code text, cycle text, expires_at timestamptz,
            source text, payment_state text, people bigint, licences bigint,
            last_active_at timestamptz, open_requests bigint)
          LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT t.id, t.name, t.code, t.status::smallint, t.created_at, p.plan_code, p.cycle,
                 p.expires_at, p.source, p.payment_state, coalesce(u.people, 0), s.licences,
                 u.last_active_at, coalesce(h.open_requests, 0)
          FROM platform.tenants t
          LEFT JOIN platform.tenant_plans p ON p.tenant_id = t.id
          LEFT JOIN (SELECT tenant_id, count(*) AS people, max(last_active_at) AS last_active_at
                     FROM platform.users WHERE status <> 2 GROUP BY tenant_id) u
            ON u.tenant_id = t.id
          LEFT JOIN (SELECT tenant_id, CASE WHEN bool_or(seats IS NULL) THEN NULL
                       ELSE sum(seats) END AS licences
                     FROM platform.licence_seats GROUP BY tenant_id) s ON s.tenant_id = t.id
          LEFT JOIN (SELECT tenant_id, count(*) AS open_requests
                     FROM platform.help_requests WHERE status <> 'closed' GROUP BY tenant_id) h
            ON h.tenant_id = t.id
          WHERE {IS_STAFF}
        $$""",
    "staff_requests(char)": f"""
        CREATE FUNCTION platform.staff_requests(p_staff char(32))
          RETURNS TABLE (id char(32), tenant_id char(32), tenant_name text, tenant_code text,
            number bigint, kind text, title text, urgent boolean, status text,
            asked_by text, assignee_id char(32), assignee text, created_at timestamptz,
            updated_at timestamptz, answered_at timestamptz, closed_at timestamptz)
          LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT h.id, h.tenant_id, t.name, t.code, h.number, h.kind, h.title, h.urgent, h.status,
                 u.name, h.assignee_id, a.name, h.created_at, h.updated_at, h.answered_at,
                 h.closed_at
          FROM platform.help_requests h
          JOIN platform.tenants t ON t.id = h.tenant_id
          JOIN platform.users u ON u.tenant_id = h.tenant_id AND u.id = h.user_id
          LEFT JOIN platform.users a ON a.id = h.assignee_id AND a.tenant_id = {SETTING}
          WHERE {IS_STAFF}
        $$""",
    "staff_find_person(char, text)": f"""
        CREATE FUNCTION platform.staff_find_person(p_staff char(32), p_email text)
          RETURNS TABLE (id char(32), tenant_id char(32), tenant_name text, tenant_code text)
          LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT u.id, u.tenant_id, t.name, t.code
          FROM platform.users u JOIN platform.tenants t ON t.id = u.tenant_id
          WHERE lower(u.email) = lower(p_email) AND {IS_STAFF}
          ORDER BY t.name
          LIMIT 20
        $$""",
}


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_staff') THEN
            CREATE ROLE platform_staff NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("platform_staff", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'platform_staff', 'MEMBER') THEN
            EXECUTE format('GRANT platform_staff TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA platform TO platform_staff")
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("CREATE SEQUENCE platform.help_request_numbers START 1001")
    op.execute("GRANT USAGE ON SEQUENCE platform.help_request_numbers TO platform_app")
    for statement in (
        f"""CREATE TABLE platform.help_requests (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          number bigint NOT NULL UNIQUE DEFAULT nextval('platform.help_request_numbers'),
          user_id char(32) NOT NULL,
          kind text NOT NULL CHECK (kind IN ('how_to', 'fault', 'billing', 'account', 'idea')),
          title text NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
          page text CHECK (length(page) <= 200),
          urgent boolean NOT NULL DEFAULT false,
          status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'waiting', 'closed')),
          assignee_id char(32) CHECK (assignee_id {HEX}),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          answered_at timestamptz, closed_at timestamptz,
          UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))""",
        "CREATE INDEX help_requests_by_tenant ON platform.help_requests (tenant_id, updated_at)",
        "CREATE INDEX help_requests_open ON platform.help_requests (created_at)"
        " WHERE status <> 'closed'",
        f"""CREATE TABLE platform.help_messages (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          request_id char(32) NOT NULL,
          user_id char(32),
          staff_name text CHECK (length(staff_name) BETWEEN 1 AND 120),
          body text NOT NULL CHECK (length(body) BETWEEN 1 AND 5000),
          at timestamptz NOT NULL DEFAULT now(),
          CHECK ((user_id IS NULL) <> (staff_name IS NULL)),
          FOREIGN KEY (tenant_id, request_id) REFERENCES platform.help_requests (tenant_id, id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))""",
        "CREATE INDEX help_messages_by_request ON platform.help_messages (request_id, at)",
        """CREATE TABLE platform.staff_members (
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          user_id char(32) NOT NULL,
          role text NOT NULL CHECK (role IN ('support', 'support_lead', 'product_owner')),
          status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, user_id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))""",
        f"""CREATE TABLE platform.staff_log (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          user_id char(32) NOT NULL,
          at timestamptz NOT NULL DEFAULT now(),
          action text NOT NULL,
          customer_id char(32) REFERENCES platform.tenants (id),
          customer_name text,
          detail text NOT NULL DEFAULT '',
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))""",
        "CREATE INDEX staff_log_by_time ON platform.staff_log (tenant_id, at)",
        f"""CREATE TABLE platform.staff_notes (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),
          user_id char(32) NOT NULL,
          customer_id char(32) NOT NULL REFERENCES platform.tenants (id),
          request_id char(32) CHECK (request_id {HEX}),
          body text NOT NULL CHECK (length(body) BETWEEN 1 AND 5000),
          at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))""",
        "CREATE INDEX staff_notes_by_customer ON platform.staff_notes (customer_id, at)",
        f"""CREATE TABLE platform.announcements (
          id char(32) PRIMARY KEY CHECK (id {HEX}),
          kind text NOT NULL CHECK (kind IN ('new', 'planned', 'problem')),
          title text NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
          body text NOT NULL DEFAULT '' CHECK (length(body) <= 500),
          audience text NOT NULL CHECK (audience IN ('everyone', 'owners', 'trials')),
          starts_at timestamptz NOT NULL,
          ends_at timestamptz NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          CHECK (ends_at >= starts_at))""",
        "CREATE INDEX announcements_by_end ON platform.announcements (ends_at)",
    ):
        op.execute(statement)
    for table in TABLES:
        op.execute(f"ALTER TABLE platform.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE platform.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON platform.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    op.execute("ALTER TABLE platform.announcements ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.announcements FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY everyone_reads ON platform.announcements FOR SELECT USING (true)")
    op.execute(
        f"CREATE POLICY staff_add ON platform.announcements FOR INSERT WITH CHECK ({HAS_STAFF})"
    )
    op.execute(
        f"CREATE POLICY staff_change ON platform.announcements FOR UPDATE USING ({HAS_STAFF})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.help_requests TO platform_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.staff_members TO platform_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.announcements TO platform_app")
    # A longer trial gets its reminders again, with the new dates (FR-027-09).
    op.execute("GRANT UPDATE (sent_at) ON platform.trial_reminders TO platform_app")
    # Written once, never changed.
    for table in ("help_messages", "staff_log", "staff_notes"):
        op.execute(f"GRANT SELECT, INSERT ON platform.{table} TO platform_app")
    for table, columns in READS.items():
        op.execute(f"GRANT SELECT ({columns}) ON platform.{table} TO platform_staff")
        op.execute(
            f"CREATE POLICY staff_reads ON platform.{table}"
            " FOR SELECT TO platform_staff USING (true)"
        )
    for name, body in FUNCTIONS.items():
        op.execute(body)
        op.execute(f"REVOKE ALL ON FUNCTION platform.{name} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION platform.{name} TO platform_app")
    op.execute("RESET ROLE")
    op.execute("GRANT CREATE ON SCHEMA platform TO platform_staff")
    for name in FUNCTIONS:
        op.execute(f"ALTER FUNCTION platform.{name} OWNER TO platform_staff")
    op.execute("REVOKE CREATE ON SCHEMA platform FROM platform_staff")


def downgrade() -> None:
    for name in FUNCTIONS:
        op.execute(f"ALTER FUNCTION platform.{name} OWNER TO platform_owner")
    op.execute("SET LOCAL ROLE platform_owner")
    for name in FUNCTIONS:
        op.execute(f"DROP FUNCTION platform.{name}")
    for table in READS:
        op.execute(f"DROP POLICY staff_reads ON platform.{table}")
        op.execute(f"REVOKE ALL ON platform.{table} FROM platform_staff")
    op.execute("REVOKE UPDATE (sent_at) ON platform.trial_reminders FROM platform_app")
    op.execute("DROP TABLE platform.announcements")
    for table in ("staff_notes", "staff_log", "staff_members", "help_messages", "help_requests"):
        op.execute(f"DROP TABLE platform.{table}")
    op.execute("DROP SEQUENCE platform.help_request_numbers")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA platform FROM platform_staff")
