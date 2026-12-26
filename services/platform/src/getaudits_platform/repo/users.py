"""SQL for users. Runs inside the request transaction; RLS limits rows to the tenant.

A user has one role (spec Q4). Users seeded by 001 with several keep them; the API shows the
first by name and replaces them all when the role is changed.
"""

from typing import Any

from psycopg import AsyncCursor, sql

from getaudits_platform.repo.companies import like_pattern

ACTIVE, ARCHIVED, INVITED = 1, 2, 3

_HAS_ACCESS = (
    "EXISTS (SELECT 1 FROM platform.user_roles ur"
    " JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
    " JOIN platform.role_policies rp ON rp.role_id = r.id"
    " JOIN platform.policies p ON p.id = rp.policy_id AND p.status = 1"
    " WHERE ur.user_id = u.id)"
)

_BASE = f"""
SELECT u.id, u.name, u.first_name, u.last_name, u.email, u.mobile_country_code, u.phone,
       u.status, u.licence_type, u.tags, u.reports_to_user_id, m.name AS reports_to_name,
       coalesce(u.responsible_location_ids, '{{}}') AS responsible_location_ids,
       u.licence_expires_at, u.last_active_at, u.is_owner,
       u.second_step_at IS NOT NULL AS second_step_on, u.created_at, u.updated_at,
       u.auth_subject, r.id AS role_id, r.name AS role_name, {_HAS_ACCESS} AS has_access,
       CASE WHEN u.status = 2 THEN 'archived'
            WHEN u.licence_expires_at IS NOT NULL AND u.licence_expires_at <= now()
              THEN 'expired'
            WHEN u.status = 3 THEN 'invited'
            ELSE 'active' END AS display_status
FROM platform.users u
LEFT JOIN LATERAL (
  SELECT r.id, r.name FROM platform.user_roles ur JOIN platform.roles r ON r.id = ur.role_id
  WHERE ur.user_id = u.id ORDER BY r.name, r.id LIMIT 1
) r ON true
LEFT JOIN platform.users m ON m.id = u.reports_to_user_id
"""  # noqa: S608  (fixed text, no input)

SORTS = {
    "name": "v.name",
    "email": "v.email",
    "licence": "v.licence_type",
    "status": "v.display_status",
    "last_active": "v.last_active_at",
    "expiry": "v.licence_expires_at",
}
STATUSES = ("active", "invited", "expired", "archived")


async def get(cur: AsyncCursor, user_id: str, *, for_update: bool = False) -> dict | None:
    if for_update:
        await cur.execute("SELECT id FROM platform.users WHERE id = %s FOR UPDATE", (user_id,))
        if await cur.fetchone() is None:
            return None
    await cur.execute(f"{_BASE} WHERE u.id = %s", (user_id,))
    return await cur.fetchone()


async def get_many(cur: AsyncCursor, ids: list[str], *, for_update: bool = False) -> list[dict]:
    """Rows by id. Locks are taken in id order, so two changes never wait for each other."""
    if for_update:
        await cur.execute(
            "SELECT id FROM platform.users WHERE id::text = ANY(%s) ORDER BY id FOR UPDATE", (ids,)
        )
    await cur.execute(f"{_BASE} WHERE u.id::text = ANY(%s) ORDER BY u.id", (ids,))
    return list(await cur.fetchall())


async def page(
    cur: AsyncCursor,
    *,
    search: str | None,
    licence: str | None,
    role_id: str | None,
    tag: str | None,
    reports_to: str | None,
    status: str | None,
    expires_before: Any,
    access: str | None,
    sort: str,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    where: list[sql.Composable] = []
    if status:
        where.append(sql.SQL("v.display_status = {}").format(sql.Literal(status)))
    else:
        where.append(sql.SQL("v.display_status <> 'archived'"))
    if search:
        where.append(
            sql.SQL("(v.name ILIKE {s} OR v.email ILIKE {s})").format(
                s=sql.Literal(like_pattern(search))
            )
        )
    if licence:
        where.append(sql.SQL("v.licence_type = {}").format(sql.Literal(licence)))
    if role_id:
        where.append(
            sql.SQL(
                "EXISTS (SELECT 1 FROM platform.user_roles x WHERE x.user_id = v.id"
                " AND x.role_id = {})"
            ).format(sql.Literal(role_id))
        )
    if tag:
        where.append(sql.SQL("{} = ANY(v.tags)").format(sql.Literal(tag)))
    if reports_to:
        where.append(sql.SQL("v.reports_to_user_id = {}").format(sql.Literal(reports_to)))
    if expires_before is not None:
        where.append(sql.SQL("v.licence_expires_at < {}").format(sql.Literal(expires_before)))
    if access == "none":
        where.append(sql.SQL("NOT v.has_access"))
    elif access == "defined":
        where.append(sql.SQL("v.has_access"))
    clause = sql.SQL(" AND ").join(where)
    source = sql.SQL("(" + _BASE + ") v")
    await cur.execute(sql.SQL("SELECT count(*) AS n FROM {} WHERE {}").format(source, clause))
    total = (await cur.fetchone())["n"]
    column = SORTS[sort.lstrip("-")]
    direction = "DESC" if sort.startswith("-") else "ASC"
    await cur.execute(
        sql.SQL(
            "SELECT * FROM {source} WHERE {where} ORDER BY {col} {dir} NULLS LAST, v.id"
            " LIMIT {limit} OFFSET {offset}"
        ).format(
            source=source,
            where=clause,
            col=sql.SQL(column),
            dir=sql.SQL(direction),
            limit=sql.Literal(limit),
            offset=sql.Literal(offset),
        )
    )
    return list(await cur.fetchall()), total


async def email_taken(cur: AsyncCursor, email: str, *, except_id: str | None = None) -> bool:
    await cur.execute(
        "SELECT 1 FROM platform.users WHERE lower(email) = lower(%s) AND id <> coalesce(%s, '')",
        (email, except_id),
    )
    return await cur.fetchone() is not None


async def insert(cur: AsyncCursor, row: dict[str, Any]) -> None:
    await cur.execute(
        "INSERT INTO platform.users (id, tenant_id, auth_subject, name, first_name, last_name,"
        " email, mobile_country_code, phone, status, licence_type, tags, reports_to_user_id,"
        " licence_expires_at)"
        " VALUES (%(id)s, %(tenant_id)s, %(auth_subject)s, %(name)s, %(first_name)s,"
        " %(last_name)s, %(email)s, %(mobile_country_code)s, %(phone)s, 3, %(licence_type)s,"
        " %(tags)s, %(reports_to_user_id)s, %(licence_expires_at)s)",
        row,
    )


async def update(cur: AsyncCursor, user_id: str, fields: dict[str, Any]) -> None:
    if not fields:
        return
    parts = [sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields]
    if "mobile_country_code" in fields or "phone" in fields:
        # 009 T29 (FR-009-36): a changed number must be verified again before it signs anyone in.
        # SET reads the old row, so this compares the stored number with the new one.
        def new(column: str) -> sql.Composable:
            return sql.Placeholder(column) if column in fields else sql.Identifier(column)

        parts.append(
            sql.SQL(
                "mobile_verified_at = CASE WHEN (mobile_country_code, phone) IS DISTINCT FROM"
                " ({code}, {phone}) THEN NULL ELSE mobile_verified_at END"
            ).format(code=new("mobile_country_code"), phone=new("phone"))
        )
    sets = sql.SQL(", ").join(parts)
    await cur.execute(
        sql.SQL("UPDATE platform.users SET {sets}, updated_at = now() WHERE id = %(id)s").format(
            sets=sets
        ),
        {**fields, "id": user_id},
    )


async def set_role(cur: AsyncCursor, tenant_id: str, user_id: str, role_id: str) -> None:
    await cur.execute("DELETE FROM platform.user_roles WHERE user_id = %s", (user_id,))
    await cur.execute(
        "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
        (tenant_id, user_id, role_id),
    )


async def role(cur: AsyncCursor, role_id: str) -> dict | None:
    await cur.execute(
        "SELECT id, name, licence_type, is_system, status FROM platform.roles WHERE id = %s",
        (role_id,),
    )
    return await cur.fetchone()


async def role_policies(cur: AsyncCursor, role_id: str) -> list[dict[str, Any]]:
    await cur.execute(
        "SELECT p.id, p.name, p.licence_type, p.is_system, p.policy_payload"
        " FROM platform.role_policies rp JOIN platform.policies p ON p.id = rp.policy_id"
        " WHERE rp.role_id = %s AND p.status = 1 ORDER BY p.name, p.id",
        (role_id,),
    )
    return list(await cur.fetchall())


async def seats_used(cur: AsyncCursor) -> dict[str, int]:
    """Seats in use per tier: active and invited users (archived users free their seat)."""
    await cur.execute(
        "SELECT licence_type, count(*) AS n FROM platform.users WHERE status IN (1, 3)"
        " GROUP BY licence_type"
    )
    return {row["licence_type"]: row["n"] for row in await cur.fetchall()}


async def seat_limits(cur: AsyncCursor) -> dict[str, int]:
    """Limits per tier; a tier with no row or a NULL limit has no limit (009 T18)."""
    await cur.execute(
        "SELECT licence_type, seats FROM platform.licence_seats WHERE seats IS NOT NULL"
    )
    return {row["licence_type"]: row["seats"] for row in await cur.fetchall()}


async def no_access_count(cur: AsyncCursor) -> int:
    await cur.execute(
        f"SELECT count(*) AS n FROM platform.users u WHERE u.status = 1 AND NOT {_HAS_ACCESS}"  # noqa: S608  (fixed text)
    )
    return (await cur.fetchone())["n"]


async def reports_to_chain(cur: AsyncCursor, start_id: str) -> list[str]:
    """Ids from `start_id` up the reports-to line (start included), stopping at a repeat."""
    await cur.execute(
        "WITH RECURSIVE up(id, next, depth) AS ("
        " SELECT id, reports_to_user_id, 0 FROM platform.users WHERE id = %s"
        " UNION ALL SELECT u.id, u.reports_to_user_id, up.depth + 1"
        " FROM platform.users u JOIN up ON u.id = up.next WHERE up.depth < 1000)"
        " CYCLE id SET looped USING path"
        " SELECT id FROM up WHERE NOT looped ORDER BY depth",
        (start_id,),
    )
    return [row["id"] for row in await cur.fetchall()]


async def location_companies(cur: AsyncCursor) -> dict[str, str]:
    await cur.execute("SELECT id, company_id FROM platform.locations WHERE status = 1")
    return {row["id"]: row["company_id"] for row in await cur.fetchall()}


async def activity(
    cur: AsyncCursor, user_id: str, *, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    await cur.execute(
        "SELECT count(*) AS n FROM platform.activity_log"
        " WHERE entity_type = 'user' AND entity_id = %s",
        (user_id,),
    )
    total = (await cur.fetchone())["n"]
    await cur.execute(
        "SELECT a.id, a.at, a.action, a.user_id, coalesce(u.name, a.user_name) AS user_name,"
        " a.before, a.after"
        " FROM platform.activity_log a LEFT JOIN platform.users u ON u.id = a.user_id"
        " WHERE a.entity_type = 'user' AND a.entity_id = %s"
        " ORDER BY a.at DESC, a.id DESC LIMIT %s OFFSET %s",
        (user_id, limit, offset),
    )
    return list(await cur.fetchall()), total


async def active_locations(cur: AsyncCursor, location_ids: list[str]) -> dict[str, str]:
    """Location id to company id, for the active locations among the ids (this tenant only)."""
    await cur.execute(
        "SELECT id, company_id FROM platform.locations WHERE status = 1 AND id::text = ANY(%s)",
        (location_ids,),
    )
    return {row["id"]: row["company_id"] for row in await cur.fetchall()}


async def responsible_candidates(cur: AsyncCursor, location_ids: list[str]) -> list[dict[str, Any]]:
    """Active, unexpired users responsible for any of the locations (004 FR-004-04)."""
    await cur.execute(
        "SELECT id, name, licence_type, responsible_location_ids::text[] AS responsible"
        " FROM platform.users"
        " WHERE status = 1 AND (licence_expires_at IS NULL OR licence_expires_at > now())"
        " AND responsible_location_ids::text[] && %s::text[]"
        " ORDER BY name, id",
        (location_ids,),
    )
    return list(await cur.fetchall())


async def policies_of_users(cur: AsyncCursor, user_ids: list[str]) -> list[dict[str, Any]]:
    """The active permission sets of each user, through their active roles."""
    await cur.execute(
        "SELECT DISTINCT ur.user_id, p.id, p.name, p.licence_type, p.is_system, p.policy_payload"
        " FROM platform.user_roles ur"
        " JOIN platform.roles r ON r.id = ur.role_id AND r.status = 1"
        " JOIN platform.role_policies rp ON rp.role_id = r.id"
        " JOIN platform.policies p ON p.id = rp.policy_id AND p.status = 1"
        " WHERE ur.user_id::text = ANY(%s) ORDER BY ur.user_id, p.id",
        (user_ids,),
    )
    return list(await cur.fetchall())


async def people(cur: AsyncCursor) -> list[dict[str, Any]]:
    await cur.execute(
        "SELECT id, name, reports_to_user_id FROM platform.users WHERE status IN (1, 3)"
        " ORDER BY name, id"
    )
    return list(await cur.fetchall())
