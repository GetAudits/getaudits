"""`GET`, `PUT` and `POST .../reset` for `/api/platform/governance` (feature 009 T14;
FR-009-18, 20; plan A10).

Reading and changing need the Governance row (configuration access: Full users). Saving and
Reset to defaults write the activity log with the fields before and after. Every signed-in
person gets the settings audits and dates need through `/me`.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims

from getaudits_platform.access import require_action
from getaudits_platform.context import request_context
from getaudits_platform.governance import DEFAULTS, FIELDS, read_governance
from getaudits_platform.schemas.governance import GovernanceIn, GovernanceOut

router = APIRouter(tags=["governance"])
FEATURE = "feat:governance"


def _fields(settings: dict[str, Any]) -> dict[str, Any]:
    return {key: settings[key] for key in FIELDS}


async def _save(ctx: Any, values: dict[str, Any], action: str) -> GovernanceOut:
    before = await read_governance(ctx.cur)
    await ctx.cur.execute(
        "INSERT INTO platform.governance_settings (tenant_id, capture_at_start,"
        " capture_at_completion, stamp_photos, gallery_photo_details, accuracy, date_format,"
        " updated_at, updated_by) VALUES (%(tenant)s, %(capture_at_start)s,"
        " %(capture_at_completion)s, %(stamp_photos)s, %(gallery_photo_details)s, %(accuracy)s,"
        " %(date_format)s, now(), %(user)s) ON CONFLICT (tenant_id) DO UPDATE SET"
        " capture_at_start = excluded.capture_at_start,"
        " capture_at_completion = excluded.capture_at_completion,"
        " stamp_photos = excluded.stamp_photos,"
        " gallery_photo_details = excluded.gallery_photo_details,"
        " accuracy = excluded.accuracy, date_format = excluded.date_format,"
        " updated_at = excluded.updated_at, updated_by = excluded.updated_by",
        {**values, "tenant": ctx.tenant_id, "user": ctx.user["id"]},
    )
    after = await read_governance(ctx.cur)
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type="governance",
        entity_id=ctx.tenant_id,
        before=_fields(before),
        after=_fields(after),
        request_id=ctx.request_id,
    )
    return GovernanceOut(**after)


@router.get(
    "/governance",
    response_model=GovernanceOut,
    response_model_by_alias=True,
    summary="The tenant's governance settings (FR-009-18)",
)
async def get_governance(
    request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> GovernanceOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "governance:portal:view")
        return GovernanceOut(**await read_governance(ctx.cur))


@router.put(
    "/governance",
    response_model=GovernanceOut,
    response_model_by_alias=True,
    summary="Save the governance settings (FR-009-18)",
)
async def put_governance(
    body: GovernanceIn, request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> GovernanceOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "governance:portal:edit")
        return await _save(ctx, body.model_dump(), "update")


@router.post(
    "/governance/reset",
    response_model=GovernanceOut,
    response_model_by_alias=True,
    summary="Reset the governance settings to their defaults (FR-009-18)",
)
async def reset_governance(
    request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> GovernanceOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "governance:portal:edit")
        return await _save(ctx, dict(DEFAULTS), "reset")
