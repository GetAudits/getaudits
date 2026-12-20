"""Notifications schema: roles, email templates, distribution rules, system and custom
notifications, preferences, in-app items, deliveries, broadcasts and their acknowledgements,
suppressed addresses, the activity log, outbox and inbox (feature 006 T23; plan A18).

Users, roles, companies, locations and checklists live in other services, so their ids here are
checked 32-character ids without a database link (ADR-002). Every table forces row-level security
on `app.tenant_id`. Nothing is deleted (constitution Article 4) except in-app items, which expire
after 90 days by design (FR-006-36): only `items` grants DELETE to `notifications_app`.

Revision ID: 0001
Revises:
"""

from alembic import op
from getaudits_shared import outbox

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
SETTING = "current_setting('app.tenant_id', true)"
SCHEMA = "notifications"
GRANTS = {
    "templates": "SELECT, INSERT, UPDATE",
    "distribution_rules": "SELECT, INSERT, UPDATE",
    "system_settings": "SELECT, INSERT, UPDATE",
    "custom_notifications": "SELECT, INSERT, UPDATE",
    "preferences": "SELECT, INSERT, UPDATE",
    "items": "SELECT, INSERT, UPDATE, DELETE",
    "deliveries": "SELECT, INSERT, UPDATE",
    "broadcasts": "SELECT, INSERT, UPDATE",
    "broadcast_acks": "SELECT, INSERT, UPDATE",
    "suppressions": "SELECT, INSERT, UPDATE",
    "activity_log": "SELECT, INSERT",
}
TABLES = list(GRANTS)
# FR-006-34: the system notifications an administrator switches on or off.
SYSTEM_KEYS = (
    "action_assigned",
    "action_due_soon",
    "action_overdue",
    "action_submitted",
    "action_rejected",
    "action_closed",
    "extension_requested",
    "extension_decided",
    "schedule_missed",
    "schedule_skipped",
    "audit_submitted",
)


def _id(col: str) -> str:
    return ID.format(col=col)


def _opt(col: str) -> str:
    return OPT_ID.format(col=col)


def _obj(col: str) -> str:
    return f"jsonb NOT NULL DEFAULT '{{}}' CHECK (jsonb_typeof({col}) = 'object')"


def _text(col: str, most: int) -> str:
    return f"text NOT NULL CHECK (btrim({col}) <> '' AND length({col}) <= {most})"


CHANNELS = "text[] NOT NULL DEFAULT '{}' CHECK (channels <@ ARRAY['in_app', 'email']::text[])"
STAMPS = (
    f" created_by {_opt('created_by')},"
    f" updated_by {_opt('updated_by')},"
    " created_at timestamptz NOT NULL DEFAULT now(),"
    " updated_at timestamptz NOT NULL DEFAULT now(),"
)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'notifications_owner') THEN
            CREATE ROLE notifications_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB
              NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'notifications_app') THEN
            CREATE ROLE notifications_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute("ALTER ROLE notifications_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE notifications_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'notifications_owner', 'MEMBER') THEN
            EXECUTE format('GRANT notifications_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA notifications TO notifications_owner")
    op.execute("REVOKE ALL ON SCHEMA notifications FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA notifications TO notifications_app")
    op.execute("SET LOCAL ROLE notifications_owner")

    # Email templates (FR-006-32): the two defaults carry a `default_key` so they are made once.
    op.execute(
        "CREATE TABLE notifications.templates ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" name {_text('name', 120)},"
        f" subject {_text('subject', 200)},"
        f" body {_text('body', 10000)},"
        " default_key text CHECK (default_key IN ('completion', 'critical')),"
        " archived boolean NOT NULL DEFAULT false,"
        " version integer NOT NULL DEFAULT 1 CHECK (version >= 1),"
        f"{STAMPS}"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE UNIQUE INDEX templates_default ON notifications.templates (tenant_id, default_key)"
        " WHERE default_key IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX templates_name ON notifications.templates (tenant_id, lower(name))"
        " WHERE NOT archived"
    )

    # Distribution rules (FR-006-31): empty checklist or location lists mean all.
    op.execute(
        "CREATE TABLE notifications.distribution_rules ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" name {_text('name', 120)},"
        " checklist_ids text[] NOT NULL DEFAULT '{}',"
        " location_ids text[] NOT NULL DEFAULT '{}',"
        f" recipients {_obj('recipients')},"
        f" template_id {_id('template_id')},"
        " active boolean NOT NULL DEFAULT true,"
        " archived boolean NOT NULL DEFAULT false,"
        f"{STAMPS}"
        " PRIMARY KEY (tenant_id, id),"
        " FOREIGN KEY (tenant_id, template_id)"
        " REFERENCES notifications.templates (tenant_id, id))"
    )

    # System notifications (FR-006-34): one row per key once an administrator changes it.
    keys = ", ".join(f"'{k}'" for k in SYSTEM_KEYS)
    op.execute(
        "CREATE TABLE notifications.system_settings ("
        f" tenant_id {_id('tenant_id')},"
        f" key text NOT NULL CHECK (key IN ({keys})),"
        " enabled boolean NOT NULL DEFAULT true,"
        f" channels {CHANNELS},"
        " user_controlled boolean NOT NULL DEFAULT true,"
        f" updated_by {_opt('updated_by')},"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, key))"
    )

    # Custom notifications (FR-006-35).
    op.execute(
        "CREATE TABLE notifications.custom_notifications ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" name {_text('name', 120)},"
        " feature text NOT NULL CHECK (feature IN ('audits', 'actions')),"
        f" trigger {_obj('trigger')},"
        f" scope {_obj('scope')},"
        f" recipients {_obj('recipients')},"
        f" channels {CHANNELS},"
        " escalation jsonb CHECK (escalation IS NULL OR jsonb_typeof(escalation) = 'object'),"
        " enabled boolean NOT NULL DEFAULT true,"
        " archived boolean NOT NULL DEFAULT false,"
        f"{STAMPS}"
        " PRIMARY KEY (tenant_id, id))"
    )

    # A person's own choices (FR-006-40): `key` is a system key or `custom:<id>`.
    op.execute(
        "CREATE TABLE notifications.preferences ("
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_id('user_id')},"
        " key text NOT NULL CHECK (length(key) BETWEEN 1 AND 64),"
        " off boolean NOT NULL DEFAULT true,"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, user_id, key))"
    )

    # In-app notifications (FR-006-36): removed after 90 days.
    op.execute(
        "CREATE TABLE notifications.items ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" user_id {_id('user_id')},"
        " key text NOT NULL CHECK (length(key) BETWEEN 1 AND 64),"
        f" title {_text('title', 300)},"
        " body text CHECK (length(body) <= 2000),"
        " link text CHECK (link IS NULL OR (link LIKE '/%' AND length(link) <= 500)),"
        " read_at timestamptz,"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX items_user ON notifications.items (tenant_id, user_id, created_at DESC)"
    )
    op.execute("CREATE INDEX items_expiry ON notifications.items (created_at)")

    # Every notification sent (FR-006-37).
    op.execute(
        "CREATE TABLE notifications.deliveries ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        " key text NOT NULL CHECK (length(key) BETWEEN 1 AND 64),"
        " feature text NOT NULL CHECK (feature IN ('audits', 'actions', 'schedules', 'reports')),"
        f" name {_text('name', 200)},"
        f" recipient {_text('recipient', 320)},"
        f" user_id {_opt('user_id')},"
        " channel text NOT NULL CHECK (channel IN ('in_app', 'email')),"
        " status text NOT NULL"
        " CHECK (status IN ('sent', 'delivered', 'bounced', 'failed', 'skipped')),"
        " reason text CHECK (length(reason) <= 500),"
        " provider_id text CHECK (length(provider_id) <= 200),"
        " event_id text CHECK (length(event_id) <= 64),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX deliveries_time ON notifications.deliveries (tenant_id, created_at DESC)"
    )
    op.execute(
        "CREATE INDEX deliveries_provider ON notifications.deliveries (provider_id)"
        " WHERE provider_id IS NOT NULL"
    )
    # BR-006-07: each distinct address once per event and notification.
    op.execute(
        "CREATE UNIQUE INDEX deliveries_once ON notifications.deliveries"
        " (tenant_id, event_id, key, channel, lower(recipient)) WHERE event_id IS NOT NULL"
    )

    # Broadcasts (FR-006-39).
    op.execute(
        "CREATE TABLE notifications.broadcasts ("
        f" tenant_id {_id('tenant_id')},"
        f" id {_id('id')},"
        f" message {_text('message', 500)},"
        " starts_at timestamptz NOT NULL,"
        " ends_at timestamptz NOT NULL,"
        " frequency text NOT NULL CHECK (frequency IN ('once', 'daily')),"
        f" audience {_obj('audience')},"
        " archived boolean NOT NULL DEFAULT false,"
        f"{STAMPS}"
        " CHECK (ends_at > starts_at),"
        " PRIMARY KEY (tenant_id, id))"
    )
    op.execute(
        "CREATE TABLE notifications.broadcast_acks ("
        f" tenant_id {_id('tenant_id')},"
        f" broadcast_id {_id('broadcast_id')},"
        f" user_id {_id('user_id')},"
        " acknowledged_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, broadcast_id, user_id),"
        " FOREIGN KEY (tenant_id, broadcast_id)"
        " REFERENCES notifications.broadcasts (tenant_id, id))"
    )

    # Addresses that bounced or complained: skipped until `until` (BR-006-07, 30 days).
    op.execute(
        "CREATE TABLE notifications.suppressions ("
        f" tenant_id {_id('tenant_id')},"
        " address text NOT NULL CHECK (address = lower(address) AND length(address) <= 320),"
        " reason text NOT NULL CHECK (reason IN ('bounce', 'complaint')),"
        " until timestamptz NOT NULL,"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, address))"
    )

    # Who changed templates, rules, notifications and broadcasts: append only.
    op.execute(
        "CREATE TABLE notifications.activity_log ("
        f" id {_id('id')} PRIMARY KEY,"
        f" tenant_id {_id('tenant_id')},"
        f" user_id {_opt('user_id')},"
        " user_name text,"
        " at timestamptz NOT NULL DEFAULT now(),"
        " action text NOT NULL, entity_type text NOT NULL, entity_id char(32) NOT NULL,"
        " before jsonb, after jsonb, request_id text)"
    )
    op.execute(
        "CREATE INDEX activity_log_entity"
        " ON notifications.activity_log (tenant_id, entity_type, entity_id)"
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE notifications.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE notifications.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON notifications.{table} "
            f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
        )
    for table, privileges in GRANTS.items():
        op.execute(f"GRANT {privileges} ON notifications.{table} TO notifications_app")
    op.execute("RESET ROLE")
    # Events in (audit, action, occurrence and report events); none go out yet.
    for statement in outbox.upgrade_sql(SCHEMA, "notifications_owner", "notifications_app"):
        op.execute(statement)


def downgrade() -> None:
    for statement in outbox.downgrade_sql(SCHEMA, "notifications_owner", "notifications_app"):
        op.execute(statement)
    op.execute("SET LOCAL ROLE notifications_owner")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE notifications.{table}")
    op.execute("RESET ROLE")
    # The schema stays because it holds the Alembic version table; roles are cluster-wide.
    op.execute("REVOKE ALL ON SCHEMA notifications FROM notifications_app, notifications_owner")
