"""Users, Owner and licence seats (feature 002, T1; plan A7, A9, A12).

- users: first and last name, mobile country code, reports to, licence expiry, last active,
  is_owner, responsible locations; status 3 means invited (plan A7).
- One active Owner per tenant (partial unique index).
- licence_seats: seats per tier, read by the runtime role, written by support commands.
- System role and policy "Owner" (FULL) for every tenant, new and existing. In an existing tenant
  the earliest active user holding the Admin role becomes the Owner.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

SETTING = "current_setting('app.tenant_id', true)"

SEED_WITH_OWNER = """
CREATE OR REPLACE FUNCTION platform.seed_tenant_defaults(p_tenant char(32)) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
  v_type char(32) := replace(gen_random_uuid()::text, '-', '');
  v_tier text;
  v_name text;
  v_policy char(32);
  v_role char(32);
BEGIN
  EXECUTE format('SET LOCAL app.tenant_id = %L', p_tenant);
  INSERT INTO platform.hierarchy_types (id, tenant_id, type, name, is_analytics_spine)
    VALUES (v_type, p_tenant, 'ORGANISATION', 'Organisation', true);
  INSERT INTO platform.hierarchy_nodes
    (id, tenant_id, hierarchy_type_id, parent_id, name, code, path)
    VALUES (replace(gen_random_uuid()::text, '-', ''), p_tenant, v_type, NULL,
            'Global Root', 'GLOBAL', '/');
  FOR v_name, v_tier IN VALUES ('Admin', 'FULL'), ('Auditor', 'LITE'), ('Guest', 'GUEST'),
                               ('Owner', 'FULL') LOOP
    PERFORM platform.add_system_role(p_tenant, v_name, v_tier);
  END LOOP;
END $$;
"""

# The 0004 version, restored on downgrade.
SEED_WITHOUT_OWNER = """
CREATE OR REPLACE FUNCTION platform.seed_tenant_defaults(p_tenant char(32)) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
  v_type char(32) := replace(gen_random_uuid()::text, '-', '');
  v_tier text;
  v_name text;
  v_policy char(32);
  v_role char(32);
BEGIN
  EXECUTE format('SET LOCAL app.tenant_id = %L', p_tenant);
  INSERT INTO platform.hierarchy_types (id, tenant_id, type, name, is_analytics_spine)
    VALUES (v_type, p_tenant, 'ORGANISATION', 'Organisation', true);
  INSERT INTO platform.hierarchy_nodes
    (id, tenant_id, hierarchy_type_id, parent_id, name, code, path)
    VALUES (replace(gen_random_uuid()::text, '-', ''), p_tenant, v_type, NULL,
            'Global Root', 'GLOBAL', '/');
  FOR v_name, v_tier IN VALUES ('Admin', 'FULL'), ('Auditor', 'LITE'), ('Guest', 'GUEST') LOOP
    v_policy := replace(gen_random_uuid()::text, '-', '');
    v_role := replace(gen_random_uuid()::text, '-', '');
    INSERT INTO platform.policies (id, tenant_id, name, description, licence_type, is_system)
      VALUES (v_policy, p_tenant, v_name, 'System policy', v_tier, true);
    INSERT INTO platform.roles (id, tenant_id, name, description, is_system, licence_type)
      VALUES (v_role, p_tenant, v_name, 'System-managed. Cannot be edited or deleted.',
              true, v_tier);
    INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)
      VALUES (p_tenant, v_role, v_policy);
  END LOOP;
END $$;
"""

ADD_SYSTEM_ROLE = """
CREATE FUNCTION platform.add_system_role(p_tenant char(32), p_name text, p_tier text)
RETURNS char(32) LANGUAGE plpgsql AS $$
DECLARE
  v_policy char(32) := replace(gen_random_uuid()::text, '-', '');
  v_role char(32) := replace(gen_random_uuid()::text, '-', '');
BEGIN
  INSERT INTO platform.policies (id, tenant_id, name, description, licence_type, is_system)
    VALUES (v_policy, p_tenant, p_name, 'System policy', p_tier, true);
  INSERT INTO platform.roles (id, tenant_id, name, description, is_system, licence_type)
    VALUES (v_role, p_tenant, p_name, 'System-managed. Cannot be edited or deleted.',
            true, p_tier);
  INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)
    VALUES (p_tenant, v_role, v_policy);
  RETURN v_role;
END $$;
"""

# Runs as the table owner with FORCE lifted for this transaction only, so it can see every tenant.
OWNER_FOR_EXISTING_TENANTS = """
DO $$
DECLARE
  v_tenant char(32);
  v_owner_role char(32);
  v_user char(32);
BEGIN
  FOR v_tenant IN SELECT id FROM platform.tenants LOOP
    EXECUTE format('SET LOCAL app.tenant_id = %L', v_tenant);
    IF NOT EXISTS (SELECT 1 FROM platform.roles WHERE name = 'Owner' AND is_system) THEN
      v_owner_role := platform.add_system_role(v_tenant, 'Owner', 'FULL');
      SELECT u.id INTO v_user FROM platform.users u
        JOIN platform.user_roles ur ON ur.user_id = u.id
        JOIN platform.roles r ON r.id = ur.role_id
        WHERE r.name = 'Admin' AND r.is_system AND u.status = 1
        ORDER BY u.created_at, u.id LIMIT 1;
      IF v_user IS NOT NULL THEN
        UPDATE platform.users SET is_owner = true WHERE id = v_user;
        DELETE FROM platform.user_roles WHERE user_id = v_user;
        INSERT INTO platform.user_roles (tenant_id, user_id, role_id)
          VALUES (v_tenant, v_user, v_owner_role);
      END IF;
    END IF;
  END LOOP;
END $$;
"""

# Undo: the Owner goes back to Admin, then the Owner rows are removed.
REMOVE_OWNER = """
DO $$
DECLARE
  v_tenant char(32);
BEGIN
  FOR v_tenant IN SELECT id FROM platform.tenants LOOP
    EXECUTE format('SET LOCAL app.tenant_id = %L', v_tenant);
    INSERT INTO platform.user_roles (tenant_id, user_id, role_id)
      SELECT ur.tenant_id, ur.user_id, admin.id FROM platform.user_roles ur
        JOIN platform.roles r ON r.id = ur.role_id AND r.name = 'Owner' AND r.is_system
        JOIN platform.roles admin ON admin.name = 'Admin' AND admin.is_system
      ON CONFLICT DO NOTHING;
    DELETE FROM platform.user_roles ur USING platform.roles r
      WHERE r.id = ur.role_id AND r.name = 'Owner' AND r.is_system;
    DELETE FROM platform.role_policies rp USING platform.roles r
      WHERE r.id = rp.role_id AND r.name = 'Owner' AND r.is_system;
    DELETE FROM platform.roles WHERE name = 'Owner' AND is_system;
    DELETE FROM platform.policies WHERE name = 'Owner' AND is_system;
  END LOOP;
END $$;
"""

TENANT_TABLES_READ = ["tenants", "users", "roles", "policies", "user_roles", "role_policies"]


def _lift_force(on: bool) -> None:
    verb = "NO FORCE" if on else "FORCE"
    for table in TENANT_TABLES_READ:
        op.execute(f"ALTER TABLE platform.{table} {verb} ROW LEVEL SECURITY")


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(
        "ALTER TABLE platform.users"
        " ADD COLUMN first_name text, ADD COLUMN last_name text,"
        " ADD COLUMN mobile_country_code text, ADD COLUMN reports_to_user_id char(32),"
        " ADD COLUMN licence_expires_at timestamptz, ADD COLUMN last_active_at timestamptz,"
        " ADD COLUMN is_owner boolean NOT NULL DEFAULT false,"
        " ADD COLUMN responsible_location_ids char(32)[] NOT NULL DEFAULT '{}'"
    )
    op.execute("ALTER TABLE platform.users DROP CONSTRAINT users_status_check")
    op.execute(
        "ALTER TABLE platform.users ADD CONSTRAINT users_status_check CHECK (status IN (1, 2, 3))"
    )
    op.execute(
        "ALTER TABLE platform.users ADD CONSTRAINT users_reports_to_fkey"
        " FOREIGN KEY (tenant_id, reports_to_user_id)"
        " REFERENCES platform.users (tenant_id, id)"
    )
    op.execute(
        "CREATE UNIQUE INDEX users_one_active_owner ON platform.users (tenant_id)"
        " WHERE is_owner AND status = 1"
    )
    op.execute(
        "CREATE TABLE platform.licence_seats ("
        " tenant_id char(32) NOT NULL REFERENCES platform.tenants (id),"
        " licence_type text NOT NULL CHECK (licence_type IN ('FULL', 'LITE', 'GUEST')),"
        " seats integer NOT NULL CHECK (seats >= 0),"
        " created_at timestamptz NOT NULL DEFAULT now(),"
        " updated_at timestamptz NOT NULL DEFAULT now(),"
        " PRIMARY KEY (tenant_id, licence_type))"
    )
    op.execute("ALTER TABLE platform.licence_seats ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE platform.licence_seats FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON platform.licence_seats "
        f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    )
    op.execute("GRANT SELECT ON platform.licence_seats TO platform_app")
    op.execute(ADD_SYSTEM_ROLE)
    op.execute(SEED_WITH_OWNER)
    _lift_force(True)
    op.execute(OWNER_FOR_EXISTING_TENANTS)
    _lift_force(False)
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("ALTER TABLE platform.roles DISABLE TRIGGER roles_system_immutable")
    op.execute("ALTER TABLE platform.policies DISABLE TRIGGER policies_system_immutable")
    _lift_force(True)
    op.execute(REMOVE_OWNER)
    _lift_force(False)
    op.execute("ALTER TABLE platform.roles ENABLE TRIGGER roles_system_immutable")
    op.execute("ALTER TABLE platform.policies ENABLE TRIGGER policies_system_immutable")
    op.execute(SEED_WITHOUT_OWNER)
    op.execute("DROP FUNCTION platform.add_system_role(char(32), text, text)")
    op.execute("DROP TABLE platform.licence_seats")
    op.execute("DROP INDEX platform.users_one_active_owner")
    op.execute("ALTER TABLE platform.users DROP CONSTRAINT users_reports_to_fkey")
    op.execute("UPDATE platform.users SET status = 2 WHERE status = 3")
    op.execute("ALTER TABLE platform.users DROP CONSTRAINT users_status_check")
    op.execute(
        "ALTER TABLE platform.users ADD CONSTRAINT users_status_check CHECK (status IN (1, 2))"
    )
    op.execute(
        "ALTER TABLE platform.users"
        " DROP COLUMN first_name, DROP COLUMN last_name, DROP COLUMN mobile_country_code,"
        " DROP COLUMN reports_to_user_id, DROP COLUMN licence_expires_at,"
        " DROP COLUMN last_active_at, DROP COLUMN is_owner, DROP COLUMN responsible_location_ids"
    )
    op.execute("RESET ROLE")
