"""Server-side action and scope checks (constitution Article 3, plan "Entitlement rules").

An action on a target is allowed when one capsule both grants the action and covers the target,
so scope and action come from the same policy. Lists are filtered with the same rule in SQL.
"""

from collections.abc import Iterable, Sequence

from getaudits_shared.entitlement import Capsule, allows_company
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import normalize_id
from psycopg import AsyncCursor, sql

from getaudits_platform.entitlements import UserEntitlement


def granting(access: UserEntitlement, feature: str, action: str) -> list[Capsule]:
    return [c for c in access.entitlement.capsules if c.grants_action(feature, action)]


def require_action(access: UserEntitlement, feature: str, action: str) -> list[Capsule]:
    """Raise 403 `forbidden` when no capsule grants the action; return the capsules that do."""
    capsules = granting(access, feature, action)
    if not capsules:
        raise ApiError(403, "forbidden", f"Not allowed: {action}")
    return capsules


def require_company(
    access: UserEntitlement,
    feature: str,
    action: str,
    company_id: str,
    company_location_ids: Iterable[str],
) -> None:
    capsules = require_action(access, feature, action)
    locations = tuple(company_location_ids)
    if not any(c.covers_company(company_id, locations) for c in capsules):
        raise ApiError(403, "out_of_scope", "Company is outside your entitlement")


def require_location(
    access: UserEntitlement, feature: str, action: str, company_id: str, location_id: str
) -> None:
    capsules = require_action(access, feature, action)
    if not any(c.covers_location(company_id, location_id) for c in capsules):
        raise ApiError(403, "out_of_scope", "Location is outside your entitlement")


def company_scope_sql(capsules: Sequence[Capsule], alias: str = "c") -> sql.Composable:
    """WHERE fragment: companies covered by at least one of the capsules."""
    if any(not c.entity_ids and not c.location_ids for c in capsules):
        return sql.SQL("true")
    entity_ids = sorted({e for c in capsules for e in c.entity_ids})
    location_ids = sorted({loc for c in capsules for loc in c.location_ids})
    col = sql.Identifier(alias, "id")
    return sql.SQL(
        "({col} = ANY({entities}::text[]) OR EXISTS (SELECT 1 FROM platform.locations sl"
        " WHERE sl.company_id = {col} AND sl.id = ANY({locations}::text[])))"
    ).format(col=col, entities=sql.Literal(entity_ids), locations=sql.Literal(location_ids))


def location_scope_sql(capsules: Sequence[Capsule], alias: str = "l") -> sql.Composable:
    """WHERE fragment: locations covered by at least one of the capsules."""
    company_col = sql.Identifier(alias, "company_id")
    id_col = sql.Identifier(alias, "id")
    parts: list[sql.Composable] = []
    for capsule in capsules:
        conditions: list[sql.Composable] = []
        if capsule.entity_ids:
            conditions.append(
                sql.SQL("{} = ANY({}::text[])").format(
                    company_col, sql.Literal(sorted(capsule.entity_ids))
                )
            )
        if capsule.location_ids:
            conditions.append(
                sql.SQL("{} = ANY({}::text[])").format(
                    id_col, sql.Literal(sorted(capsule.location_ids))
                )
            )
        if not conditions:
            return sql.SQL("true")
        parts.append(sql.SQL("(") + sql.SQL(" AND ").join(conditions) + sql.SQL(")"))
    if not parts:
        return sql.SQL("false")
    return sql.SQL("(") + sql.SQL(" OR ").join(parts) + sql.SQL(")")


async def company_location_ids(cur: AsyncCursor, company_id: str) -> list[str]:
    await cur.execute("SELECT id FROM platform.locations WHERE company_id = %s", (company_id,))
    return [row["id"] for row in await cur.fetchall()]


async def check_company_header(
    cur: AsyncCursor, access: UserEntitlement, header: str | None
) -> str | None:
    """Validate `X-Company-Id`: it must name an existing company the user is entitled to."""
    if header is None or not header.strip():
        return None
    try:
        company_id = normalize_id(header)
    except ValueError as exc:
        raise ApiError(400, "invalid_company_id", "X-Company-Id is not a valid id") from exc
    await cur.execute("SELECT id FROM platform.companies WHERE id = %s", (company_id,))
    exists = await cur.fetchone()
    locations = await company_location_ids(cur, company_id) if exists else []
    if not exists or not allows_company(access.entitlement, company_id, locations):
        raise ApiError(403, "company_not_entitled", "Company is outside your entitlement")
    return company_id
