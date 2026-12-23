"""People and roles a checklist author may name on a question (019 T4; FR-019-05).

The builder's "When it fails" settings name people and roles to tell when the question fails.
Authors hold `checklist:portal:edit`, not necessarily user or role view access, so this read is
gated on that. It lists every active person and role in the tenant, names only: the people may
be anyone the audit's result concerns.
"""

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError

from getaudits_platform.context import request_context
from getaudits_platform.routes.users import ClaimsDep
from getaudits_platform.schemas.base import ApiModel

router = APIRouter(tags=["checklists"])

GATE = ("feat:checklists", "checklist:portal:edit")


class Named(ApiModel):
    id: str
    name: str


class ChecklistPicksOut(ApiModel):
    users: list[Named]
    roles: list[Named]


@router.get(
    "/checklist-picks",
    response_model=ChecklistPicksOut,
    response_model_by_alias=True,
    summary="Active people and roles a question may notify when it fails",
)
async def checklist_picks(request: Request, claims: ClaimsDep) -> ChecklistPicksOut:
    async with request_context(request, claims) as ctx:
        if not any(c.grants_action(*GATE) for c in ctx.access.entitlement.capsules):
            raise ApiError(403, "forbidden", "Not allowed: checklist editing")
        await ctx.cur.execute(
            "SELECT id, name FROM platform.users"
            " WHERE status = 1 AND (licence_expires_at IS NULL OR licence_expires_at > now())"
            " ORDER BY name, id"
        )
        users = [Named(id=r["id"], name=r["name"]) for r in await ctx.cur.fetchall()]
        await ctx.cur.execute(
            "SELECT id, name FROM platform.roles WHERE status = 1 ORDER BY name, id"
        )
        roles = [Named(id=r["id"], name=r["name"]) for r in await ctx.cur.fetchall()]
    return ChecklistPicksOut(users=users, roles=roles)
