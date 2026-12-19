"""What someone raising an action may pick (006 T13; FR-006-01, 02, 20).

People who raise actions hold actions access, not necessarily location or user view access, so
this read is gated on `action:portal:create`. It returns the active locations of one company
the caller's actions scope covers, and every active person: raising an action is how work is
handed to someone else. Third parties are typed by email in the dialog, not picked here.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import normalize_id
from pydantic import Field

from getaudits_platform.context import request_context
from getaudits_platform.routes.users import ClaimsDep
from getaudits_platform.schemas.audit_picks import SetupField
from getaudits_platform.schemas.schedule_picks import PickLocation, PickPerson, SchedulePicksOut

router = APIRouter(tags=["actions"])

ACTIONS = "feat:actions"
CREATE = "action:portal:create"


class ActionPicksOut(SchedulePicksOut):
    """Active locations of one company in the caller's actions scope, every active person, and
    the active custom fields asked for by id (a configuration's fields, FR-006-23)."""

    fields: list[SetupField] = Field(default_factory=list)


@router.get(
    "/action-picks",
    response_model=ActionPicksOut,
    response_model_by_alias=True,
    summary="Locations and people for raising an action (FR-006-01, 02)",
)
async def action_picks(
    request: Request,
    claims: ClaimsDep,
    company_id: Annotated[str, Query(alias="companyId")],
    field_ids: Annotated[list[str] | None, Query(alias="fieldIds", max_length=50)] = None,
) -> ActionPicksOut:
    try:
        company = normalize_id(company_id)
    except ValueError as exc:
        raise ApiError(
            422, "invalid_company", "companyId must be a 32-character id", {"field": "companyId"}
        ) from exc
    try:
        fields_asked = [normalize_id(f) for f in field_ids or []]
    except ValueError as exc:
        raise ApiError(
            422, "invalid_id", "fieldIds must be 32-character ids", {"field": "fieldIds"}
        ) from exc
    async with request_context(request, claims) as ctx:
        capsules = [c for c in ctx.access.entitlement.capsules if c.grants_action(ACTIONS, CREATE)]
        if not capsules:
            raise ApiError(403, "forbidden", f"Not allowed: {CREATE}")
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
        await ctx.cur.execute(
            "SELECT id, name, email, tags FROM platform.users"
            " WHERE status = 1 AND (licence_expires_at IS NULL OR licence_expires_at > now())"
            " ORDER BY name, id"
        )
        people = [
            PickPerson(id=r["id"], name=r["name"], email=r["email"], tags=list(r["tags"] or []))
            for r in await ctx.cur.fetchall()
        ]
        fields: list[SetupField] = []
        if fields_asked:
            await ctx.cur.execute(
                "SELECT id, field_name, display_name, field_type, options, default_value, mandatory"
                " FROM platform.custom_fields WHERE status = 1 AND id::text = ANY (%s)"
                " ORDER BY field_name, id",
                (fields_asked,),
            )
            fields = [
                SetupField(
                    id=r["id"],
                    field_name=r["field_name"],
                    display_name=r["display_name"],
                    field_type=r["field_type"],
                    options=[str(o) for o in r["options"] or []],
                    default_value=r["default_value"],
                    mandatory=r["mandatory"],
                )
                for r in await ctx.cur.fetchall()
            ]
    return ActionPicksOut(locations=locations, users=people, fields=fields)
