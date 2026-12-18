"""Append-only activity log, immutable system roles and policies, tenant seed function.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

FUNCTIONS = """
CREATE FUNCTION platform.reject_activity_log_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'activity_log is append-only' USING ERRCODE = 'integrity_constraint_violation';
END $$;

CREATE FUNCTION platform.reject_system_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.is_system THEN
    RAISE EXCEPTION 'system rows cannot be edited or deleted'
      USING ERRCODE = 'integrity_constraint_violation';
  END IF;
  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END $$;

-- Creates the hierarchy root, the three system policies and roles for one existing tenant.
-- Run by the owner (or a superuser) when a tenant is created, never by the runtime role.
-- The tenant setting stays set until the caller's transaction ends.
CREATE FUNCTION platform.seed_tenant_defaults(p_tenant char(32)) RETURNS void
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

TRIGGERS = """
CREATE TRIGGER activity_log_append_only BEFORE UPDATE OR DELETE ON platform.activity_log
  FOR EACH ROW EXECUTE FUNCTION platform.reject_activity_log_change();
CREATE TRIGGER activity_log_no_truncate BEFORE TRUNCATE ON platform.activity_log
  FOR EACH STATEMENT EXECUTE FUNCTION platform.reject_activity_log_change();
CREATE TRIGGER roles_system_immutable BEFORE UPDATE OR DELETE ON platform.roles
  FOR EACH ROW EXECUTE FUNCTION platform.reject_system_change();
CREATE TRIGGER policies_system_immutable BEFORE UPDATE OR DELETE ON platform.policies
  FOR EACH ROW EXECUTE FUNCTION platform.reject_system_change();
"""


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute(FUNCTIONS)
    op.execute(TRIGGERS)
    op.execute("REVOKE ALL ON FUNCTION platform.seed_tenant_defaults(char) FROM PUBLIC")
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    op.execute("DROP TRIGGER IF EXISTS policies_system_immutable ON platform.policies")
    op.execute("DROP TRIGGER IF EXISTS roles_system_immutable ON platform.roles")
    op.execute("DROP TRIGGER IF EXISTS activity_log_no_truncate ON platform.activity_log")
    op.execute("DROP TRIGGER IF EXISTS activity_log_append_only ON platform.activity_log")
    op.execute("DROP FUNCTION IF EXISTS platform.seed_tenant_defaults(char)")
    op.execute("DROP FUNCTION IF EXISTS platform.reject_system_change()")
    op.execute("DROP FUNCTION IF EXISTS platform.reject_activity_log_change()")
    op.execute("RESET ROLE")
