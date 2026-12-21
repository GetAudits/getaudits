"""Sign-in methods, password expiry and mobile codes (feature 009 T29; FR-009-35 to 37; plan A17).

- Governance gains which sign-in methods a tenant offers (email and password, mobile and code; at
  least one stays on) and password expiry (off, 90 or 180 days).
- A user's mobile number (`mobile_country_code` and `phone`, from 002) gains `mobile_verified_at`;
  `password_changed_at` starts the expiry clock (existing users start now).
- `mobile_codes` keeps every code GetAudits sends (to verify a number or to sign in), as a hash
  only, so the limits of FR-009-36 can be counted per number. A right sign-in code becomes a
  one-time `proof` row: the platform answers Cognito's custom challenge with it and Cognito's
  verify trigger redeems it through the platform (plan A17). Rows are updated, never deleted
  (Article 4).
- The sign-in page at a tenant's address asks which methods to show before anyone is signed in,
  so `platform.sign_in_tenant(code)` reads the tenant and its two switches by tenant code. It is
  owned by `platform_sign_in`, a role without login that may read those columns only.

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"
ID = "char(32) NOT NULL CHECK ({col} ~ '^[0-9a-f]{{32}}$')"


def _id(col: str) -> str:
    return ID.format(col=col)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_sign_in') THEN
            CREATE ROLE platform_sign_in NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(
        "ALTER ROLE platform_sign_in NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE"
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'platform_sign_in', 'MEMBER') THEN
            EXECUTE format('GRANT platform_sign_in TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA platform TO platform_sign_in")

    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "ALTER TABLE platform.governance_settings"
        " ADD COLUMN password_sign_in boolean NOT NULL DEFAULT true,"
        " ADD COLUMN mobile_sign_in boolean NOT NULL DEFAULT false,"
        " ADD COLUMN password_expiry_days smallint NOT NULL DEFAULT 0"
        " CHECK (password_expiry_days IN (0, 90, 180)),"
        " ADD CONSTRAINT governance_one_sign_in_method CHECK (password_sign_in OR mobile_sign_in)"
    )
    op.execute(
        "ALTER TABLE platform.users"
        " ADD COLUMN mobile_verified_at timestamptz,"
        " ADD COLUMN password_changed_at timestamptz NOT NULL DEFAULT now()"
    )
    op.execute(
        "CREATE INDEX users_by_mobile ON platform.users (tenant_id, mobile_country_code, phone)"
        " WHERE mobile_verified_at IS NOT NULL"
    )
    op.execute(
        "CREATE TABLE platform.mobile_codes ("
        f" tenant_id {_id('tenant_id')} REFERENCES platform.tenants (id),"
        f" id {_id('id')},"
        f" user_id {_id('user_id')},"
        " purpose text NOT NULL CHECK (purpose IN ('verify', 'sign_in', 'proof')),"
        " phone text NOT NULL CHECK (phone ~ '^\\+[1-9][0-9]{6,15}$'),"
        " code_hash text NOT NULL,"
        " expires_at timestamptz NOT NULL,"
        " attempts smallint NOT NULL DEFAULT 0 CHECK (attempts >= 0),"
        " used_at timestamptz,"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, id),"
        " FOREIGN KEY (tenant_id, user_id) REFERENCES platform.users (tenant_id, id))"
    )
    op.execute(
        "CREATE INDEX mobile_codes_by_phone ON platform.mobile_codes (tenant_id, phone, created_at)"
    )
    op.execute("ALTER TABLE platform.mobile_codes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.mobile_codes FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.mobile_codes "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON platform.mobile_codes TO platform_app")

    # The tenant lookup by code: these columns only, as `platform_sign_in`.
    op.execute("GRANT SELECT (id, code, status) ON platform.tenants TO platform_sign_in")
    op.execute(
        "GRANT SELECT (tenant_id, password_sign_in, mobile_sign_in)"
        " ON platform.governance_settings TO platform_sign_in"
    )
    op.execute(
        "CREATE POLICY sign_in_reads_tenants ON platform.tenants"
        " FOR SELECT TO platform_sign_in USING (true)"
    )
    op.execute(
        "CREATE POLICY sign_in_reads_methods ON platform.governance_settings"
        " FOR SELECT TO platform_sign_in USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION platform.sign_in_tenant(p_code text)
          RETURNS TABLE (tenant_id char(32), password_sign_in boolean, mobile_sign_in boolean)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT t.id, coalesce(g.password_sign_in, true), coalesce(g.mobile_sign_in, false)
          FROM platform.tenants t
          LEFT JOIN platform.governance_settings g ON g.tenant_id = t.id
          WHERE lower(t.code) = lower(p_code) AND t.status = 1
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION platform.sign_in_tenant(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION platform.sign_in_tenant(text) TO platform_app")
    op.execute("RESET ROLE")
    op.execute("GRANT CREATE ON SCHEMA platform TO platform_sign_in")
    op.execute("ALTER FUNCTION platform.sign_in_tenant(text) OWNER TO platform_sign_in")
    op.execute("REVOKE CREATE ON SCHEMA platform FROM platform_sign_in")


def downgrade() -> None:
    op.execute("ALTER FUNCTION platform.sign_in_tenant(text) OWNER TO platform_owner")
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP FUNCTION platform.sign_in_tenant(text)")
    op.execute("DROP POLICY sign_in_reads_methods ON platform.governance_settings")
    op.execute("DROP POLICY sign_in_reads_tenants ON platform.tenants")
    op.execute("REVOKE ALL ON platform.governance_settings FROM platform_sign_in")
    op.execute("REVOKE ALL ON platform.tenants FROM platform_sign_in")
    op.execute("DROP TABLE platform.mobile_codes")
    op.execute("DROP INDEX platform.users_by_mobile")
    op.execute(
        "ALTER TABLE platform.users DROP COLUMN password_changed_at,"
        " DROP COLUMN mobile_verified_at"
    )
    op.execute(
        "ALTER TABLE platform.governance_settings DROP CONSTRAINT governance_one_sign_in_method,"
        " DROP COLUMN password_expiry_days, DROP COLUMN mobile_sign_in,"
        " DROP COLUMN password_sign_in"
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA platform FROM platform_sign_in")
