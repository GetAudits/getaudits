"""`GET` and `PUT /api/platform/tenant/get-started` (feature 008 T4; FR-008-02, 04; plan A7).

Anyone signed in to the tenant may read it; changing it needs full checklist access (the people
the get started page is for). Every change writes the activity log.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims

from getaudits_platform.access import granting, require_action
from getaudits_platform.context import request_context
from getaudits_platform.entitlements import UserEntitlement
from getaudits_platform.schemas.get_started import GetStartedIn, GetStartedOut, MeGetStarted

router = APIRouter(tags=["get started"])
CHECKLISTS = "feat:checklists"
# Only the full level grants archive, so it marks full checklist access (002 plan A5).
CHECKLIST_FULL = "checklist:portal:archive"
_SELECT = "SELECT id, industry, get_started_done_at FROM platform.tenants"


def _out(row: dict[str, Any]) -> GetStartedOut:
    return GetStartedOut(
        industry=row["industry"],
        done=row["get_started_done_at"] is not None,
        done_at=row["get_started_done_at"],
    )


def me_get_started(access: UserEntitlement, tenant: dict[str, Any]) -> MeGetStarted:
    """`/me`'s field: required for full checklist access while the tenant is not done."""
    full = bool(granting(access, CHECKLISTS, CHECKLIST_FULL))
    return MeGetStarted(
        required=full and tenant["get_started_done_at"] is None, industry=tenant["industry"]
    )


@router.get("/tenant/get-started", response_model=GetStartedOut, response_model_by_alias=True)
async def get_get_started(
    request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> GetStartedOut:
    async with request_context(request, claims) as ctx:
        await ctx.cur.execute(_SELECT)
        row = await ctx.cur.fetchone()
    return _out(row)


@router.put("/tenant/get-started", response_model=GetStartedOut, response_model_by_alias=True)
async def put_get_started(
    body: GetStartedIn, request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> GetStartedOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, CHECKLISTS, CHECKLIST_FULL)
        await ctx.cur.execute(_SELECT + " FOR UPDATE")
        before = await ctx.cur.fetchone()
        await ctx.cur.execute(
            "UPDATE platform.tenants SET"
            " industry = CASE WHEN %(set_industry)s THEN %(industry)s ELSE industry END,"
            " get_started_done_at = CASE WHEN %(done)s"
            " THEN coalesce(get_started_done_at, now()) ELSE get_started_done_at END,"
            " get_started_done_by = CASE WHEN %(done)s AND get_started_done_at IS NULL"
            " THEN %(user)s ELSE get_started_done_by END,"
            " updated_at = now()"
            " WHERE id = %(tenant)s RETURNING id, industry, get_started_done_at",
            {
                "set_industry": "industry" in body.model_fields_set,
                "industry": body.industry,
                "done": bool(body.done),
                "user": ctx.user["id"],
                "tenant": ctx.tenant_id,
            },
        )
        row = await ctx.cur.fetchone()
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            action="get_started_update",
            entity_type="tenant",
            entity_id=ctx.tenant_id,
            before=_plain(before),
            after=_plain(row),
            request_id=ctx.request_id,
        )
    return _out(row)


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in row.items()}
