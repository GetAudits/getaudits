"""Database roles and the platform schema.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Roles are cluster-wide, so create them only when missing. No passwords here: the
    # deployment sets each role's credential from its secret.
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_owner') THEN
            CREATE ROLE platform_owner LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
          END IF;
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'platform_app') THEN
            CREATE ROLE platform_app LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE
              NOINHERIT;
          END IF;
        END $$
        """
    )
    # Keep the guarantees even if the roles already existed with other attributes.
    op.execute("ALTER ROLE platform_owner NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    op.execute("ALTER ROLE platform_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE")
    # Lets the migration user (not a superuser on a managed database) act as the owner.
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT pg_has_role(current_user, 'platform_owner', 'MEMBER') THEN
            EXECUTE format('GRANT platform_owner TO %I', current_user);
          END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE, CREATE ON SCHEMA platform TO platform_owner")
    op.execute("REVOKE ALL ON SCHEMA platform FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA platform TO platform_app")


def downgrade() -> None:
    # The schema stays because it holds the Alembic version table. Roles are cluster-wide and
    # may serve other databases, so they stay too.
    op.execute("REVOKE ALL ON SCHEMA platform FROM platform_app, platform_owner")
