"""Platform tables.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
STATUS = "smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2))"
TIER = "text NOT NULL CHECK ({col} IN ('FULL', 'LITE', 'GUEST'))"
STAMPS = (
    "created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()"
)


def idcol(name: str = "id") -> str:
    return f"{name} {ID.format(col=name)}"


def tier(name: str) -> str:
    return f"{name} {TIER.format(col=name)}"


TABLES = [
    f"""CREATE TABLE platform.tenants (
      {idcol()} PRIMARY KEY, name text NOT NULL, code text NOT NULL UNIQUE,
      storage_code text, ref_code text, status {STATUS}, auth_realm text,
      seat_limits jsonb NOT NULL DEFAULT '{{}}'::jsonb, deleted_at timestamptz, {STAMPS})""",
    f"""CREATE TABLE platform.hierarchy_types (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      type text NOT NULL, name text NOT NULL, is_analytics_spine boolean NOT NULL DEFAULT false,
      status {STATUS}, {STAMPS}, UNIQUE (tenant_id, type))""",
    f"""CREATE TABLE platform.hierarchy_nodes (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      hierarchy_type_id char(32) NOT NULL REFERENCES platform.hierarchy_types (id),
      hierarchy_level_id char(32), parent_id char(32) REFERENCES platform.hierarchy_nodes (id),
      name text NOT NULL, code text NOT NULL, path text NOT NULL,
      metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb, status {STATUS},
      tags text[] NOT NULL DEFAULT '{{}}', {STAMPS}, UNIQUE (tenant_id, code))""",
    f"""CREATE TABLE platform.companies (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      name text NOT NULL, code text NOT NULL, description text, status {STATUS}, {STAMPS},
      UNIQUE (tenant_id, code))""",
    f"""CREATE TABLE platform.locations (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      company_id char(32) NOT NULL REFERENCES platform.companies (id),
      name text NOT NULL, code text NOT NULL, tags text[] NOT NULL DEFAULT '{{}}',
      street text, city text, state text, postcode text, country text,
      latitude double precision CHECK (latitude BETWEEN -90 AND 90),
      longitude double precision CHECK (longitude BETWEEN -180 AND 180),
      time_zone text NOT NULL CHECK (time_zone ~ '^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$'),
      hierarchy_node_id char(32) REFERENCES platform.hierarchy_nodes (id),
      status {STATUS}, {STAMPS}, UNIQUE (tenant_id, code))""",
    "CREATE INDEX locations_tenant_company_idx ON platform.locations (tenant_id, company_id)",
    f"""CREATE TABLE platform.users (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      auth_subject text NOT NULL, name text NOT NULL, email text, phone text, status {STATUS},
      tags text[] NOT NULL DEFAULT '{{}}',
      hierarchy_node_id char(32) REFERENCES platform.hierarchy_nodes (id),
      {tier("licence_type")}, {STAMPS}, UNIQUE (tenant_id, auth_subject))""",
    f"""CREATE TABLE platform.roles (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      hierarchy_node_id char(32) REFERENCES platform.hierarchy_nodes (id),
      name text NOT NULL, description text, is_system boolean NOT NULL DEFAULT false,
      status {STATUS}, {tier("licence_type")}, {STAMPS}, UNIQUE (tenant_id, name))""",
    f"""CREATE TABLE platform.policies (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      name text NOT NULL, description text, {tier("licence_type")},
      is_system boolean NOT NULL DEFAULT false, policy_payload jsonb, status {STATUS}, {STAMPS},
      UNIQUE (tenant_id, name))""",
    f"""CREATE TABLE platform.user_roles (
      {idcol("tenant_id")} REFERENCES platform.tenants (id),
      user_id char(32) NOT NULL REFERENCES platform.users (id),
      role_id char(32) NOT NULL REFERENCES platform.roles (id),
      created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, user_id, role_id))""",
    f"""CREATE TABLE platform.role_policies (
      {idcol("tenant_id")} REFERENCES platform.tenants (id),
      role_id char(32) NOT NULL REFERENCES platform.roles (id),
      policy_id char(32) NOT NULL REFERENCES platform.policies (id),
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, role_id, policy_id))""",
    f"""CREATE TABLE platform.code_counters (
      {idcol("tenant_id")} REFERENCES platform.tenants (id), kind text NOT NULL,
      next_value integer NOT NULL DEFAULT 1, {STAMPS}, PRIMARY KEY (tenant_id, kind))""",
    f"""CREATE TABLE platform.activity_log (
      {idcol()} PRIMARY KEY, {idcol("tenant_id")} REFERENCES platform.tenants (id),
      user_id char(32), at timestamptz NOT NULL DEFAULT now(), action text NOT NULL,
      entity_type text NOT NULL, entity_id char(32) NOT NULL, before jsonb, after jsonb,
      request_id text)""",
    "CREATE INDEX activity_log_entity_idx"
    " ON platform.activity_log (tenant_id, entity_type, entity_id)",
]

DROP_ORDER = [
    "activity_log",
    "code_counters",
    "role_policies",
    "user_roles",
    "policies",
    "roles",
    "users",
    "locations",
    "companies",
    "hierarchy_nodes",
    "hierarchy_types",
    "tenants",
]


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for statement in TABLES:
        op.execute(statement)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for table in DROP_ORDER:
        op.execute(f"DROP TABLE IF EXISTS platform.{table}")
    op.execute("RESET ROLE")
