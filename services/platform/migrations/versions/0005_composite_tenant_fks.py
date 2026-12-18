"""Composite tenant foreign keys (plan A22): a row can only point at a row of its own tenant.

Each tenant table with an id gets UNIQUE (tenant_id, id). Every foreign key between tenant tables
becomes (tenant_id, <column>) -> (tenant_id, id). Nullable columns keep working: with MATCH
SIMPLE a null column skips the check.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

ID_TABLES = [
    "hierarchy_types",
    "hierarchy_nodes",
    "companies",
    "locations",
    "users",
    "roles",
    "policies",
    "activity_log",
]
# (child table, column, parent table); old single-column names follow PostgreSQL's default.
FKS = [
    ("hierarchy_nodes", "hierarchy_type_id", "hierarchy_types"),
    ("hierarchy_nodes", "parent_id", "hierarchy_nodes"),
    ("locations", "company_id", "companies"),
    ("locations", "hierarchy_node_id", "hierarchy_nodes"),
    ("users", "hierarchy_node_id", "hierarchy_nodes"),
    ("roles", "hierarchy_node_id", "hierarchy_nodes"),
    ("user_roles", "user_id", "users"),
    ("user_roles", "role_id", "roles"),
    ("role_policies", "role_id", "roles"),
    ("role_policies", "policy_id", "policies"),
]


def _single(child: str, column: str) -> str:
    return f"{child}_{column}_fkey"


def _composite(child: str, column: str) -> str:
    return f"{child}_tenant_{column}_fkey"


def upgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for table in ID_TABLES:
        op.execute(
            f"ALTER TABLE platform.{table} ADD CONSTRAINT {table}_tenant_id_id_key"
            " UNIQUE (tenant_id, id)"
        )
    for child, column, parent in FKS:
        op.execute(f"ALTER TABLE platform.{child} DROP CONSTRAINT {_single(child, column)}")
        op.execute(
            f"ALTER TABLE platform.{child} ADD CONSTRAINT {_composite(child, column)}"
            f" FOREIGN KEY (tenant_id, {column}) REFERENCES platform.{parent} (tenant_id, id)"
        )
    op.execute("RESET ROLE")


def downgrade() -> None:
    op.execute("SET LOCAL ROLE platform_owner")
    for child, column, parent in FKS:
        op.execute(f"ALTER TABLE platform.{child} DROP CONSTRAINT {_composite(child, column)}")
        op.execute(
            f"ALTER TABLE platform.{child} ADD CONSTRAINT {_single(child, column)}"
            f" FOREIGN KEY ({column}) REFERENCES platform.{parent} (id)"
        )
    for table in ID_TABLES:
        op.execute(f"ALTER TABLE platform.{table} DROP CONSTRAINT {table}_tenant_id_id_key")
    op.execute("RESET ROLE")
