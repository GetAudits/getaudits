"""What the workflows remote may pick and name (009 T5; FR-009-01, 02, 05).

The workflow editor scopes a workflow to companies, locations and departments and names
approvers by person or role; the Pending approvals list and the approval page name approvers.
Workflow set up is `workflow:portal:view` and deciding is `approval:portal:view`, neither of
which brings user or role view access, so this read is gated on either. Companies and locations
are limited to the caller's scope on those features; people, roles and departments are every
active one, because an approver may sit outside the scope they approve.
"""

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError
from psycopg import sql

from getaudits_platform.context import request_context
from getaudits_platform.routes.notification_picks import Named, NotificationLocation, PickCompany
from getaudits_platform.routes.users import ClaimsDep
from getaudits_platform.schemas.base import ApiModel
from getaudits_platform.schemas.schedule_picks import PickPerson

router = APIRouter(tags=["workflows"])

GATES = (
    ("feat:workflows", "workflow:portal:view"),
    ("feat:approvals", "approval:portal:view"),
)


class WorkflowPicksOut(ApiModel):
    companies: list[PickCompany]
    locations: list[NotificationLocation]
    users: list[PickPerson]
    roles: list[Named]
    departments: list[Named]


@router.get(
    "/workflow-picks",
    response_model=WorkflowPicksOut,
    response_model_by_alias=True,
    summary="Companies, locations, people, roles and departments for workflows and approvals",
)
async def workflow_picks(request: Request, claims: ClaimsDep) -> WorkflowPicksOut:
    async with request_context(request, claims) as ctx:
        capsules = [
            c
            for c in ctx.access.entitlement.capsules
            if any(c.grants_action(feature, action) for feature, action in GATES)
        ]
        if not capsules:
            raise ApiError(403, "forbidden", "Not allowed: workflows")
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
        for key in ("roles", "departments"):
            await ctx.cur.execute(
                sql.SQL(
                    "SELECT id, name FROM platform.{} WHERE status = 1 ORDER BY name, id"
                ).format(sql.Identifier(key))
            )
            named[key] = [Named(id=r["id"], name=r["name"]) for r in await ctx.cur.fetchall()]
    return WorkflowPicksOut(
        companies=list(companies.values()),
        locations=locations,
        users=people,
        roles=named["roles"],
        departments=named["departments"],
    )
