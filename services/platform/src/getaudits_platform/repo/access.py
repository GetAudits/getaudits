"""SQL for roles and permission sets. Runs inside the request transaction; RLS limits rows."""

from typing import Any

from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_platform.repo.companies import like_pattern

_IN_USE_USERS = (
    "SELECT DISTINCT u.id, u.name FROM platform.user_roles ur"
    " JOIN platform.users u ON u.id = ur.user_id AND u.status IN (1, 3)"
)

POLICY_SELECT = """
SELECT p.id, p.name, p.description, p.licence_type, p.is_system, p.status, p.policy_payload,
       p.created_at, p.updated_at,
       (SELECT count(*) FROM platform.role_policies rp
          JOIN platform.roles r ON r.id = rp.role_id AND r.status = 1
         WHERE rp.policy_id = p.id) AS role_count,
       (SELECT count(DISTINCT ur.user_id) FROM platform.role_policies rp
          JOIN platform.roles r ON r.id = rp.role_id AND r.status = 1
          JOIN platform.user_roles ur ON ur.role_id = r.id
          JOIN platform.users u ON u.id = ur.user_id AND u.status IN (1, 3)
         WHERE rp.policy_id = p.id) AS user_count
FROM platform.policies p
"""

ROLE_SELECT = """
SELECT r.id, r.name, r.description, r.licence_type, r.is_system, r.status, r.created_at,
       r.updated_at,
       coalesce((SELECT json_agg(json_build_object('id', p.id, 'name', p.name,
                                 'licence_type', p.licence_type) ORDER BY p.name, p.id)
                   FROM platform.role_policies rp JOIN platform.policies p ON p.id = rp.policy_id
                  WHERE rp.role_id = r.id), '[]'::json) AS policies,
       (SELECT count(*) FROM platform.user_roles ur
          JOIN platform.users u ON u.id = ur.user_id AND u.status IN (1, 3)
         WHERE ur.role_id = r.id) AS user_count
FROM platform.roles r
"""


def _filters(alias: str, *, status: int, search: str | None, licence: str | None) -> sql.Composable:
    where: list[sql.Composable] = [
        sql.SQL("{} = {}").format(sql.Identifier(alias, "status"), sql.Literal(status))
    ]
    if search:
        where.append(
            sql.SQL("{} ILIKE {}").format(
                sql.Identifier(alias, "name"), sql.Literal(like_pattern(search))
            )
        )
    if licence:
        where.append(
            sql.SQL("{} = {}").format(sql.Identifier(alias, "licence_type"), sql.Literal(licence))
        )
    return sql.SQL(" AND ").join(where)


async def _page(
    cur: AsyncCursor, select: str, table: str, alias: str, clause: sql.Composable, limit, offset
) -> tuple[list[dict[str, Any]], int]:
    await cur.execute(
        sql.SQL("SELECT count(*) AS n FROM {} {} WHERE {}").format(
            sql.Identifier("platform", table), sql.Identifier(alias), clause
        )
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        sql.SQL(select)
        + sql.SQL(" WHERE {} ORDER BY {} DESC, {}, {} LIMIT {} OFFSET {}").format(
            clause,
            sql.Identifier(alias, "is_system"),
            sql.Identifier(alias, "name"),
            sql.Identifier(alias, "id"),
            sql.Literal(limit),
            sql.Literal(offset),
        )
    )
    return list(await cur.fetchall()), total


async def policy_page(cur, *, status, search, licence, limit, offset):
    clause = _filters("p", status=status, search=search, licence=licence)
    return await _page(cur, POLICY_SELECT, "policies", "p", clause, limit, offset)


async def role_page(cur, *, status, search, licence, limit, offset):
    clause = _filters("r", status=status, search=search, licence=licence)
    return await _page(cur, ROLE_SELECT, "roles", "r", clause, limit, offset)


async def get_policy(cur: AsyncCursor, policy_id: str, *, lock: bool = False) -> dict | None:
    if lock:
        await cur.execute("SELECT id FROM platform.policies WHERE id = %s FOR UPDATE", (policy_id,))
    await cur.execute(POLICY_SELECT + " WHERE p.id = %s", (policy_id,))
    return await cur.fetchone()


async def get_role(cur: AsyncCursor, role_id: str, *, lock: bool = False) -> dict | None:
    if lock:
        await cur.execute("SELECT id FROM platform.roles WHERE id = %s FOR UPDATE", (role_id,))
    await cur.execute(ROLE_SELECT + " WHERE r.id = %s", (role_id,))
    return await cur.fetchone()


async def policies_by_id(cur: AsyncCursor, ids: list[str]) -> list[dict[str, Any]]:
    await cur.execute(
        "SELECT id, name, licence_type, is_system, policy_payload, status FROM platform.policies"
        " WHERE id = ANY(%s::text[]) ORDER BY name, id",
        (ids,),
    )
    return list(await cur.fetchall())


async def insert_policy(cur: AsyncCursor, row: dict[str, Any]) -> None:
    await cur.execute(
        "INSERT INTO platform.policies (id, tenant_id, name, description, licence_type,"
        " policy_payload) VALUES (%s, %s, %s, %s, %s, %s)",
        (
            row["id"],
            row["tenant_id"],
            row["name"],
            row["description"],
            row["licence_type"],
            Jsonb(row["policy_payload"]),
        ),
    )


async def update_policy(cur: AsyncCursor, policy_id: str, fields: dict[str, Any]) -> None:
    values = {k: Jsonb(v) if k == "policy_payload" else v for k, v in fields.items()}
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in values
    )
    await cur.execute(
        sql.SQL("UPDATE platform.policies SET {}, updated_at = now() WHERE id = %(id)s").format(
            sets
        ),
        {**values, "id": policy_id},
    )


async def insert_role(cur: AsyncCursor, row: dict[str, Any]) -> None:
    await cur.execute(
        "INSERT INTO platform.roles (id, tenant_id, name, description, licence_type)"
        " VALUES (%(id)s, %(tenant_id)s, %(name)s, %(description)s, %(licence_type)s)",
        row,
    )


async def update_role(cur: AsyncCursor, role_id: str, fields: dict[str, Any]) -> None:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL("UPDATE platform.roles SET {}, updated_at = now() WHERE id = %(id)s").format(sets),
        {**fields, "id": role_id},
    )


async def set_role_policies(
    cur: AsyncCursor, tenant_id: str, role_id: str, policy_ids: list[str]
) -> None:
    await cur.execute("DELETE FROM platform.role_policies WHERE role_id = %s", (role_id,))
    for policy_id in policy_ids:
        await cur.execute(
            "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)"
            " VALUES (%s, %s, %s)",
            (tenant_id, role_id, policy_id),
        )


async def role_users(cur: AsyncCursor, role_id: str) -> list[dict[str, Any]]:
    await cur.execute(_IN_USE_USERS + " WHERE ur.role_id = %s ORDER BY u.name, u.id", (role_id,))
    return list(await cur.fetchall())


async def remove_role_from_users(cur: AsyncCursor, role_id: str, user_ids: list[str]) -> None:
    await cur.execute(
        "DELETE FROM platform.user_roles WHERE role_id = %s AND user_id = ANY(%s::text[])",
        (role_id, user_ids),
    )


async def policy_in_active_roles(cur: AsyncCursor, policy_id: str) -> bool:
    await cur.execute(
        "SELECT 1 FROM platform.role_policies rp JOIN platform.roles r ON r.id = rp.role_id"
        " WHERE rp.policy_id = %s AND r.status = 1 LIMIT 1",
        (policy_id,),
    )
    return await cur.fetchone() is not None
