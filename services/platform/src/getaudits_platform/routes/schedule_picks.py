"""What a schedule's author may pick (004 T11; FR-004-03; plan A6).

The schedule wizard needs the company's locations and the people to assign. Its users hold
schedules access, not necessarily location or user view access, so this read is gated on the
schedules actions that create or change a schedule or reassign an occurrence, and returns
only what they may pick.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import normalize_id

from getaudits_platform.context import request_context
from getaudits_platform.routes.users import ClaimsDep
from getaudits_platform.schemas.schedule_picks import PickLocation, PickPerson, SchedulePicksOut

router = APIRouter(tags=["schedules"])

SCHEDULES = "feat:schedules"
AUTHOR_ACTIONS = ("schedule:portal:create", "schedule:portal:edit", "schedule:portal:reassign")
OTHERS = "schedule:portal:others"


@router.get(
    "/schedule-picks",
    response_model=SchedulePicksOut,
    response_model_by_alias=True,
    summary="Locations and people a schedule's author may pick (FR-004-03)",
)
async def schedule_picks(
    request: Request,
    claims: ClaimsDep,
    company_id: Annotated[str, Query(alias="companyId")],
) -> SchedulePicksOut:
    try:
        company = normalize_id(company_id)
    except ValueError as exc:
        raise ApiError(422, "invalid_company", "companyId must be a 32-character id") from exc
    async with request_context(request, claims) as ctx:
        capsules = [
            c
            for c in ctx.access.entitlement.capsules
            if any(c.grants_action(SCHEDULES, a) for a in AUTHOR_ACTIONS)
        ]
        if not capsules:
            raise ApiError(403, "forbidden", "Not allowed: schedule:portal:create")
        await ctx.cur.execute(
            "SELECT id, name, code, time_zone, company_id, tags FROM platform.locations"
            " WHERE status = 1 AND company_id::text = %s ORDER BY name, id",
            (company,),
        )
        locations = [
            PickLocation(
                id=r["id"],
                name=r["name"],
                code=r["code"],
                time_zone=r["time_zone"],
                company_id=r["company_id"],
                tags=list(r["tags"] or []),
            )
            for r in await ctx.cur.fetchall()
            if any(c.covers_location(r["company_id"], r["id"]) for c in capsules)
        ]
        # Assigning other people needs `others` (FR-004-30); without it, only the author.
        others = any(c.grants_action(SCHEDULES, OTHERS) for c in capsules)
        await ctx.cur.execute(
            "SELECT id, name, email, tags FROM platform.users"
            " WHERE status = 1 AND (licence_expires_at IS NULL OR licence_expires_at > now())"
            " AND (%s OR auth_subject = %s) ORDER BY name, id",
            (others, claims.sub),
        )
        people = [
            PickPerson(id=r["id"], name=r["name"], email=r["email"], tags=list(r["tags"] or []))
            for r in await ctx.cur.fetchall()
        ]
    return SchedulePicksOut(locations=locations, users=people)
