"""Sign-up and the free trial (feature 021 T1; FR-021-02, 03, 06, 07; plan Parts).

- `tenant_plans.source` gains `trial`: a tenant that signed up itself starts on a trial plan.
- `sign_up_attempts` keeps one row per tenant made by sign-up: when, and SHA-256 hashes of the
  email and of the address it came from (never the address itself), so the limits of FR-021-07
  can be counted. It is a tenant table like any other (forced row-level security).
- Sign-up runs as `platform_app`, which cannot see other tenants. Two narrow functions do what
  it may not:
  - `platform.sign_up_check(email_hash, address_hash, per_hour, per_day, code_base)` says
    whether the limits refuse the sign-up and which company code is free. It is owned by
    `platform_sign_up`, a role without login that may read only those hashes, their times and
    tenant codes.
  - `platform.start_trial(name, code, days)` creates the tenant named by the caller's
    `app.tenant_id`, seeds its defaults and starts its trial. It is owned by `platform_owner`,
    the owner of the tables and of `seed_tenant_defaults`; row-level security still applies, so
    it can write only the tenant the caller set.

Rows are never deleted (Article 4).

Revision ID: 0020
Revises: 0019
"""

from alembic import op
from getaudits_shared.roles import harden_role

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_sign_up') THEN
            CREATE ROLE platform_sign_up NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    op.execute(harden_role("platform_sign_up", login=False))
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'platform_sign_up', 'MEMBER') THEN
            EXECUTE format('GRANT platform_sign_up TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA platform TO platform_sign_up")

    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("ALTER TABLE platform.tenant_plans DROP CONSTRAINT tenant_plans_source_check")
    op.execute(
        "ALTER TABLE platform.tenant_plans ADD CONSTRAINT tenant_plans_source_check"
        " CHECK (source IN ('provider', 'support', 'trial'))"
    )
    op.execute(
        "CREATE TABLE platform.sign_up_attempts ("
        " tenant_id char(32) PRIMARY KEY CHECK (tenant_id ~ '^[0-9a-f]{32}$')"
        " REFERENCES platform.tenants (id),"
        " at timestamptz NOT NULL DEFAULT now(),"
        " email_hash char(64) NOT NULL CHECK (email_hash ~ '^[0-9a-f]{64}$'),"
        " address_hash char(64) NOT NULL CHECK (address_hash ~ '^[0-9a-f]{64}$'))"
    )
    op.execute("CREATE INDEX sign_up_attempts_by_email ON platform.sign_up_attempts (email_hash)")
    op.execute(
        "CREATE INDEX sign_up_attempts_by_address ON platform.sign_up_attempts (address_hash, at)"
    )
    op.execute("CREATE INDEX sign_up_attempts_by_time ON platform.sign_up_attempts (at)")
    op.execute("ALTER TABLE platform.sign_up_attempts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.sign_up_attempts FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON platform.sign_up_attempts "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT, INSERT ON platform.sign_up_attempts TO platform_app")

    # What the check may read across tenants: these columns only, as `platform_sign_up`.
    op.execute(
        "GRANT SELECT (at, email_hash, address_hash) ON platform.sign_up_attempts"
        " TO platform_sign_up"
    )
    op.execute("GRANT SELECT (code) ON platform.tenants TO platform_sign_up")
    op.execute(
        "CREATE POLICY sign_up_reads_attempts ON platform.sign_up_attempts"
        " FOR SELECT TO platform_sign_up USING (true)"
    )
    op.execute(
        "CREATE POLICY sign_up_reads_codes ON platform.tenants"
        " FOR SELECT TO platform_sign_up USING (true)"
    )
    op.execute(
        """
        CREATE FUNCTION platform.sign_up_check(
            p_email_hash text, p_address_hash text, p_per_hour integer, p_per_day integer,
            p_code_base text)
          RETURNS TABLE (refusal text, code text)
          LANGUAGE sql STABLE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
          SELECT
            CASE
              WHEN EXISTS (SELECT 1 FROM platform.sign_up_attempts a
                           WHERE a.email_hash = p_email_hash) THEN 'email_in_use'
              WHEN (SELECT count(*) FROM platform.sign_up_attempts a
                    WHERE a.address_hash = p_address_hash
                      AND a.at > now() - interval '1 hour') >= p_per_hour THEN 'sign_up_busy'
              WHEN (SELECT count(*) FROM platform.sign_up_attempts a
                    WHERE a.at > now() - interval '1 day') >= p_per_day THEN 'sign_up_busy'
            END,
            (SELECT c.candidate
             FROM (SELECT CASE WHEN n = 1 THEN p_code_base ELSE p_code_base || n::text END
                            AS candidate, n
                   FROM generate_series(1, 9999) AS n) c
             WHERE NOT EXISTS (SELECT 1 FROM platform.tenants t
                               WHERE upper(t.code) = upper(c.candidate))
             ORDER BY c.n
             LIMIT 1)
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION platform.start_trial(p_name text, p_code text, p_days integer)
          RETURNS void
          LANGUAGE plpgsql VOLATILE SECURITY DEFINER
          SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE
          v_tenant text := current_setting('app.tenant_id', true);
        BEGIN
          IF v_tenant IS NULL OR v_tenant !~ '^[0-9a-f]{32}$' THEN
            RAISE EXCEPTION 'start_trial needs app.tenant_id set to the new tenant';
          END IF;
          IF p_days IS NULL OR p_days < 1 OR p_days > 60 THEN
            RAISE EXCEPTION 'a trial lasts 1 to 60 days';
          END IF;
          INSERT INTO platform.tenants (id, name, code) VALUES (v_tenant, p_name, p_code);
          PERFORM platform.seed_tenant_defaults(v_tenant::char(32));
          INSERT INTO platform.tenant_plans
            (tenant_id, plan_code, cycle, expires_at, source, payment_state, updated_at)
          VALUES (v_tenant, 'trial', NULL, now() + make_interval(days => p_days), 'trial', 'ok',
                  now());
        END
        $$
        """
    )
    for fn in (
        "platform.sign_up_check(text, text, integer, integer, text)",
        "platform.start_trial(text, text, integer)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {fn} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {fn} TO platform_app")
    op.execute("RESET ROLE")
    op.execute("GRANT CREATE ON SCHEMA platform TO platform_sign_up")
    op.execute(
        "ALTER FUNCTION platform.sign_up_check(text, text, integer, integer, text)"
        " OWNER TO platform_sign_up"
    )
    op.execute("REVOKE CREATE ON SCHEMA platform FROM platform_sign_up")


def downgrade() -> None:
    op.execute(
        "ALTER FUNCTION platform.sign_up_check(text, text, integer, integer, text)"
        " OWNER TO platform_owner"
    )
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP FUNCTION platform.sign_up_check(text, text, integer, integer, text)")
    op.execute("DROP FUNCTION platform.start_trial(text, text, integer)")
    op.execute("DROP POLICY sign_up_reads_codes ON platform.tenants")
    op.execute("REVOKE ALL ON platform.tenants FROM platform_sign_up")
    op.execute("DROP TABLE platform.sign_up_attempts")
    op.execute("ALTER TABLE platform.tenant_plans DROP CONSTRAINT tenant_plans_source_check")
    op.execute(
        "ALTER TABLE platform.tenant_plans ADD CONSTRAINT tenant_plans_source_check"
        " CHECK (source IN ('provider', 'support'))"
    )
    op.execute("RESET ROLE")
    op.execute("REVOKE USAGE ON SCHEMA platform FROM platform_sign_up")
