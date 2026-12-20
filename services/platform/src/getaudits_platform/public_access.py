"""What an API key may touch in the platform's public routes (feature 011 T4; FR-011-02, 04).

A key's grant has one capsule: the actions its permissions give, and the companies and locations
it is limited to (empty means the whole tenant). The checks match the product's (002 plan A6): a
record is covered when its company and its location are inside the limits; a new location can be
made only by a key with no location limit, since a listed-locations key cannot cover a new one.
"""

from __future__ import annotations

from getaudits_shared.access_grant import GrantCapsule, GrantClaims
from getaudits_shared.errors import ApiError
from psycopg import sql

FORBIDDEN = "This API key does not have the permission for this"
OUT_OF_SCOPE = "This API key is limited to other companies or locations"


def capsules_for(grant: GrantClaims, feature: str, action: str) -> list[GrantCapsule]:
    """The capsules granting `action`; 403 `forbidden` when there are none."""
    found = [c for c in grant.capsules if action in c.grants.get(feature, ())]
    if not found:
        raise ApiError(403, "forbidden", FORBIDDEN)
    return found


def covers(capsules: list[GrantCapsule], company_id: str, location_id: str | None) -> bool:
    """`location_id` None means a new location, which a location limit cannot cover."""
    for capsule in capsules:
        if capsule.entity_ids and company_id not in capsule.entity_ids:
            continue
        if capsule.location_ids and (
            location_id is None or location_id not in capsule.location_ids
        ):
            continue
        return True
    return False


def require_covered(capsules: list[GrantCapsule], company_id: str, location_id: str | None) -> None:
    if not covers(capsules, company_id, location_id):
        raise ApiError(403, "out_of_scope", OUT_OF_SCOPE)


def location_scope_sql(capsules: list[GrantCapsule], alias: str = "l") -> sql.Composable:
    """A WHERE condition on a locations row for the key's limits."""
    parts: list[sql.Composable] = []
    for capsule in capsules:
        terms: list[sql.Composable] = []
        if capsule.entity_ids:
            terms.append(
                sql.SQL("{} = ANY({})").format(
                    sql.Identifier(alias, "company_id"), sql.Literal(list(capsule.entity_ids))
                )
            )
        if capsule.location_ids:
            terms.append(
                sql.SQL("{} = ANY({})").format(
                    sql.Identifier(alias, "id"), sql.Literal(list(capsule.location_ids))
                )
            )
        if not terms:
            return sql.SQL("true")
        parts.append(sql.SQL("(") + sql.SQL(" AND ").join(terms) + sql.SQL(")"))
    return sql.SQL("(") + sql.SQL(" OR ").join(parts) + sql.SQL(")") if parts else sql.SQL("false")
