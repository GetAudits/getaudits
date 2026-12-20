"""Public API keys (feature 011 T1; FR-011-01, 02, 04; plan A1, A6).

Only hashes of keys are stored. The prefix is unique across all tenants so the authorizer (T2)
can find a key before it knows the tenant. A rotated key keeps its previous hash until
`previous_until` (24 hours). Keys are revoked, never deleted (constitution article 4); a name is
unique among a tenant's keys that are not revoked. Permissions are the documented list; company
and location scope are id lists checked by the API (empty means the whole tenant).

Revision ID: 0011
Revises: 0010
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
OPT_ID = "char(32) CHECK ({col} ~ '^[0-9a-f]{{32}}$')"
IDS = (
    "text[] NOT NULL DEFAULT '{{}}'"
    " CHECK (array_to_string({col}, ',') ~ '^([0-9a-f]{{32}}(,|$))*$')"
)
HASH = "char(64) CHECK ({col} ~ '^[0-9a-f]{{64}}$')"
PERMISSIONS = (
    "reporting:read",
    "locations:write",
    "users:write",
    "departments:write",
    "actions:read",
    "actions:write",
    "schedules:read",
    "schedules:write",
)


def upgrade() -> None:
    allowed = ", ".join(f"'{p}'" for p in PERMISSIONS)
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "CREATE TABLE platform.api_keys ("
        f" id {ID.format(col='id')} PRIMARY KEY,"
        f" tenant_id {ID.format(col='tenant_id')} REFERENCES platform.tenants (id),"
        " name text NOT NULL CHECK (btrim(name) <> '' AND length(name) <= 100),"
        " prefix char(8) NOT NULL CHECK (prefix ~ '^[0-9a-f]{8}$'),"
        f" secret_hash {HASH.format(col='secret_hash')} NOT NULL,"
        f" previous_hash {HASH.format(col='previous_hash')},"
        " previous_until timestamptz,"
        " permissions text[] NOT NULL"
        f" CHECK (cardinality(permissions) > 0 AND permissions <@ ARRAY[{allowed}]::text[]),"
        f" company_ids {IDS.format(col='company_ids')},"
        f" location_ids {IDS.format(col='location_ids')},"
        " expires_at timestamptz,"
        f" created_by {ID.format(col='created_by')},"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " last_used_at timestamptz,"
        " revoked_at timestamptz,"
        f" revoked_by {OPT_ID.format(col='revoked_by')},"
        " gateway_key_id text CHECK (length(gateway_key_id) <= 128),"
        " CHECK ((previous_hash IS NULL) = (previous_until IS NULL)),"
        " CHECK ((revoked_at IS NULL) = (revoked_by IS NULL)),"
        " UNIQUE (tenant_id, id),"
        " FOREIGN KEY (tenant_id, created_by) REFERENCES platform.users (tenant_id, id))"
    )
    op.execute("CREATE UNIQUE INDEX api_keys_prefix_unique ON platform.api_keys (prefix)")
    op.execute(
        "CREATE UNIQUE INDEX api_keys_active_name_unique"
        " ON platform.api_keys (tenant_id, lower(btrim(name))) WHERE revoked_at IS NULL"
    )
    op.execute("ALTER TABLE platform.api_keys ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.api_keys FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.api_keys "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.api_keys TO platform_app")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TABLE platform.api_keys")
    op.execute("RESET ROLE")
