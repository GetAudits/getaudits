"""API key lookup for the authorizer (feature 011 T2; FR-011-04; plan A5).

The authorizer sees a key before it knows the tenant, and every table forces row-level security.
`platform.api_key_lookup(prefix)` returns the one key with that prefix, with only what the
authorizer needs (no names of people, no gateway id). Like the actions reminder sweep it runs as
the no-login role `platform_keys`, which may read only those columns. Everything after the lookup
(the tenant's status, recording last use) runs in the key's own tenant transaction as
`platform_app`.

Revision ID: 0012
Revises: 0011
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

COLUMNS = (
    "id, tenant_id, name, prefix, secret_hash, previous_hash, previous_until, permissions,"
    " company_ids, location_ids, expires_at, revoked_at"
)
GRANTED = f"SELECT ({COLUMNS}) ON platform.api_keys"
SIGNATURE = "platform.api_key_lookup(char)"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_keys') THEN
            CREATE ROLE platform_keys NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("platform_keys", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'platform_keys', 'MEMBER') THEN
            EXECUTE format('GRANT platform_keys TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA platform TO platform_keys")
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(f"GRANT {GRANTED} TO platform_keys")
    op.execute(
        "CREATE POLICY authorizer_finds_keys ON platform.api_keys"
        " FOR SELECT TO platform_keys USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION platform.api_key_lookup(p_prefix char(8))
          RETURNS TABLE (
            id char(32), tenant_id char(32), name text, secret_hash char(64),
            previous_hash char(64), previous_until timestamptz, permissions text[],
            company_ids text[], location_ids text[], expires_at timestamptz,
            revoked_at timestamptz
          )
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT k.id, k.tenant_id, k.name, k.secret_hash, k.previous_hash, k.previous_until,
                 k.permissions, k.company_ids, k.location_ids, k.expires_at, k.revoked_at
          FROM platform.api_keys k WHERE k.prefix = p_prefix
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {SIGNATURE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO platform_app")
    op.execute("RESET ROLE")
    # A new owner needs CREATE on the schema only for the moment of the change.
    op.execute("GRANT CREATE ON SCHEMA platform TO platform_keys")
    op.execute(f"ALTER FUNCTION {SIGNATURE} OWNER TO platform_keys")
    op.execute("REVOKE CREATE ON SCHEMA platform FROM platform_keys")


def downgrade() -> None:
    op.execute(f"ALTER FUNCTION {SIGNATURE} OWNER TO platform_owner")
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(f"DROP FUNCTION {SIGNATURE}")
    op.execute("DROP POLICY authorizer_finds_keys ON platform.api_keys")
    op.execute(f"REVOKE {GRANTED} FROM platform_keys")
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA platform FROM platform_keys")
