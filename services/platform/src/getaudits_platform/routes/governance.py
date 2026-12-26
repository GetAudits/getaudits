"""`GET`, `PUT` and `POST .../reset` for `/api/platform/governance` (feature 009 T14;
FR-009-18, 20; plan A10).

Reading and changing need the Governance row (configuration access: Full users). Saving and
Reset to defaults write the activity log with the fields before and after. Every signed-in
person gets the settings audits and dates need through `/me`.

Sign-in methods and password expiry (009 T29; FR-009-35, 37) are saved on their own with
`PUT .../governance/sign-in`, by the tenant's Owner only, and Reset to defaults leaves them alone
so it can never lock anyone out. Mobile sign-in can be turned on only where SMS is set up.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError

from getaudits_platform.access import require_action
from getaudits_platform.context import request_context
from getaudits_platform.governance import DEFAULTS, FIELDS, SIGN_IN_FIELDS, read_governance
from getaudits_platform.schemas.governance import GovernanceIn, GovernanceOut, SignInIn

router = APIRouter(tags=["governance"])
FEATURE = "feat:governance"


def _fields(settings: dict[str, Any], keys: tuple[str, ...] = FIELDS) -> dict[str, Any]:
    return {key: settings[key] for key in keys}


def _out(request: Request, settings: dict[str, Any]) -> GovernanceOut:
    return GovernanceOut(**settings, sms_available=request.app.state.sms is not None)


async def _save(request: Request, ctx: Any, values: dict[str, Any], action: str) -> GovernanceOut:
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
    return _out(request, after)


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
        return _out(request, await read_governance(ctx.cur))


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
        return await _save(request, ctx, body.model_dump(), "update")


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
        return await _save(request, ctx, dict(DEFAULTS), "reset")


async def _check_second_step(ctx: Any, before: dict[str, Any], values: dict[str, Any]) -> None:
    """FR-031-10, and no choice that would leave people unable to sign in."""
    rule = values["second_step_rule"]
    if rule not in ("nobody", before["second_step_rule"]) and ctx.user["second_step_at"] is None:
        raise ApiError(
            409, "second_step_first", "Your own second step must be on before you ask others for one"
        )
    if values["password_sign_in"]:
        return
    if rule != "nobody":
        raise ApiError(
            409, "second_step_needs_password", "A second step needs email and password sign-in on"
        )
    await ctx.cur.execute(
        "SELECT 1 FROM platform.users WHERE second_step_at IS NOT NULL AND status = 1 LIMIT 1"
    )
    if before["password_sign_in"] and await ctx.cur.fetchone() is not None:
        raise ApiError(
            409,
            "second_step_in_use",
            "Some people sign in with a password and a second step. Keep email and password on",
        )


@router.put(
    "/governance/sign-in",
    response_model=GovernanceOut,
    response_model_by_alias=True,
    summary="Save the sign-in methods and password expiry (FR-009-35, 37); Owner only",
)
async def put_sign_in(
    body: SignInIn, request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> GovernanceOut:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "governance:portal:edit")
        if not ctx.user["is_owner"]:
            raise ApiError(403, "owner_only", "Only the owner changes how people sign in")
        if body.mobile_sign_in and request.app.state.sms is None:
            raise ApiError(
                409, "sms_unavailable", "Text messages are not set up, so mobile sign-in stays off"
            )
        before = await read_governance(ctx.cur)
        values = body.model_dump()
        for key in ("session_idle_minutes", "session_max_hours", "second_step_rule"):
            if values[key] is None:
                values[key] = before[key]
        await _check_second_step(ctx, before, values)
        await ctx.cur.execute(
            "INSERT INTO platform.governance_settings (tenant_id, password_sign_in,"
            " mobile_sign_in, password_expiry_days, session_idle_minutes, session_max_hours,"
            " second_step_rule, updated_at, updated_by)"
            " VALUES (%(tenant)s, %(password_sign_in)s, %(mobile_sign_in)s,"
            " %(password_expiry_days)s, %(session_idle_minutes)s, %(session_max_hours)s,"
            " %(second_step_rule)s, now(), %(user)s)"
            " ON CONFLICT (tenant_id) DO UPDATE SET password_sign_in = excluded.password_sign_in,"
            " mobile_sign_in = excluded.mobile_sign_in,"
            " password_expiry_days = excluded.password_expiry_days,"
            " session_idle_minutes = excluded.session_idle_minutes,"
            " session_max_hours = excluded.session_max_hours,"
            " second_step_rule = excluded.second_step_rule,"
            " updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            {**values, "tenant": ctx.tenant_id, "user": ctx.user["id"]},
        )
        after = await read_governance(ctx.cur)
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            action="update",
            entity_type="governance",
            entity_id=ctx.tenant_id,
            before=_fields(before, SIGN_IN_FIELDS),
            after=_fields(after, SIGN_IN_FIELDS),
            request_id=ctx.request_id,
        )
        return _out(request, after)
