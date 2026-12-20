"""What a notification administrator may pick (006 T26; FR-006-31, 35, 39).

Distribution rules, custom notifications and broadcasts name companies, locations, people,
roles, a level of the location hierarchy and departments. Notification administrators hold
`notification_setting:portal:view` or `distribution:portal:view`, not necessarily user or role
view access, so this read is gated on either. Companies and locations are limited to the
caller's scope on those features; people, roles, levels and departments are every active one,
because a notification may go to anyone in the tenant.
"""

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError
from psycopg import sql

from getaudits_platform.context import request_context
from getaudits_platform.routes.users import ClaimsDep
from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.schedule_picks import PickPerson

router = APIRouter(tags=["notifications"])

GATES = (
    ("feat:notifications_admin", "notification_setting:portal:view"),
    ("feat:distribution", "distribution:portal:view"),
)


class Named(ApiModel):
    id: str
    name: str


class PickCompany(Named):
    code: str


class NotificationLocation(Named):
    code: str
    company_id: str
    company_name: str


class NotificationPicksOut(ApiModel):
    companies: list[PickCompany]
    locations: list[NotificationLocation]
    users: list[PickPerson]
    roles: list[Named]
    levels: list[Named]
    departments: list[Named]


@router.get(
    "/notification-picks",
    response_model=NotificationPicksOut,
    response_model_by_alias=True,
    summary="Companies, locations, people, roles, levels and departments for notifications",
)
async def notification_picks(request: Request, claims: ClaimsDep) -> NotificationPicksOut:
    async with request_context(request, claims) as ctx:
        capsules = [
            c
            for c in ctx.access.entitlement.capsules
            if any(c.grants_action(feature, action) for feature, action in GATES)
        ]
        if not capsules:
            raise ApiError(403, "forbidden", "Not allowed: notification settings")
        await ctx.cur.execute(
            "SELECT l.id, l.name, l.code, l.company_id,"
            " c.name AS company_name, c.code AS company_code"
            " FROM platform.locations l JOIN platform.companies c ON c.id = l.company_id"
            " WHERE l.status = 1 AND c.status = 1 ORDER BY c.name, l.name, l.id"
        )
        locations: list[NotificationLocation] = []
        companies: dict[str, PickCompany] = {}
        for r in await ctx.cur.fetchall():
            if not any(c.covers_location(r["company_id"], r["id"]) for c in capsules):
                continue
            locations.append(
                NotificationLocation(
                    id=r["id"],
                    name=r["name"],
                    code=r["code"],
                    company_id=r["company_id"],
                    company_name=r["company_name"],
                )
            )
            companies.setdefault(
                r["company_id"],
                PickCompany(id=r["company_id"], name=r["company_name"], code=r["company_code"]),
            )
        await ctx.cur.execute(
            "SELECT id, name, email, tags FROM platform.users"
            " WHERE status = 1 AND (licence_expires_at IS NULL OR licence_expires_at > now())"
            " ORDER BY name, id"
        )
        people = [
            PickPerson(id=r["id"], name=r["name"], email=r["email"], tags=list(r["tags"] or []))
            for r in await ctx.cur.fetchall()
        ]
        named: dict[str, list[Named]] = {}
        for key, table in (
            ("roles", "roles"),
            ("levels", "hierarchy_types"),
            ("departments", "departments"),
        ):
            await ctx.cur.execute(
                sql.SQL(
                    "SELECT id, name FROM platform.{} WHERE status = 1 ORDER BY name, id"
                ).format(sql.Identifier(table))
            )
            named[key] = [Named(id=r["id"], name=r["name"]) for r in await ctx.cur.fetchall()]
    return NotificationPicksOut(
        companies=list(companies.values()),
        locations=locations,
        users=people,
        roles=named["roles"],
        levels=named["levels"],
        departments=named["departments"],
    )
