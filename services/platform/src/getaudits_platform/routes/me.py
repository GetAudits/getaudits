"""`GET /api/platform/me` (FR-001-11, AC-001-02)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from getaudits_shared.ai import ai_on
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.entitlement import visible_company_ids

from getaudits_platform import second_step
from getaudits_platform.billing import TRIAL, read_only, read_plan, renewal_notice
from getaudits_platform.context import request_context
from getaudits_platform.entitlements import active_companies, load_roles
from getaudits_platform.governance import me_fields, password_expired, read_governance
from getaudits_platform.routes.get_started import me_get_started
from getaudits_platform.routes.help import me_announcements
from getaudits_platform.schemas.billing import MeBilling
from getaudits_platform.schemas.governance import MeGovernance
from getaudits_platform.schemas.me import (
    CompanyRef,
    EntitlementOut,
    MeResponse,
    MeTenant,
    MeUser,
)
from getaudits_platform.staff import IDLE_MINUTES, staff_policies, staff_role

router = APIRouter()
COPILOT = "feat:copilot"


@router.get("/me", response_model=MeResponse, summary="Signed-in user, tenant and entitlement")
async def get_me(
    request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> MeResponse:
    async with request_context(request, claims, before_second_step=True) as ctx:
        # "Last active" (FR-002-15, plan A6): written at most every five minutes.
        await ctx.cur.execute(
            "UPDATE platform.users SET last_active_at = now() WHERE id = %s"
            " AND (last_active_at IS NULL OR last_active_at < now() - interval '5 minutes')",
            (ctx.user["id"],),
        )
        roles = await load_roles(ctx.cur, ctx.user["id"])
        await ctx.cur.execute(
            "SELECT id, name, code, industry, get_started_done_at FROM platform.tenants"
        )
        tenant = await ctx.cur.fetchone()
        companies = await active_companies(ctx.cur)
        governance = await read_governance(ctx.cur)
        plan = await read_plan(ctx.cur)
        await ctx.cur.execute("SELECT enabled, notice_version FROM platform.ai_switch")
        switch = await ctx.cur.fetchone()
        announcements = await me_announcements(
            ctx.cur,
            owner=bool(ctx.user["is_owner"]),
            trial=plan is not None and plan["source"] == TRIAL,
        )
        role = await staff_role(
            ctx.cur, tenant["code"], ctx.user, request.app.state.staff_tenant or ""
        )
    # 010 T9 (FR-010-02): while AI is off, Copilot is left out, so the host shows no menu item;
    # `flags.ai` tells the remotes whether to show Create with AI, Convert document and AI
    # insights. The copilot service still checks the switch on every request.
    ai = bool(switch and ai_on(switch["enabled"], switch["notice_version"]))
    policies = ctx.access.policies_payload()
    if not ai:
        policies.pop(COPILOT, None)
    fields = me_fields(governance)
    if role is not None:
        policies |= staff_policies(role)
        # 033 (FR-033-12): staff need a second step and are signed out sooner.
        fields["session_idle_minutes"] = min(fields["session_idle_minutes"], IDLE_MINUTES)
    visible = set(
        visible_company_ids(ctx.access.entitlement, {c["id"]: c["location_ids"] for c in companies})
    )
    user = ctx.user
    now = datetime.now(UTC)
    return MeResponse(
        user=MeUser(
            id=user["id"],
            name=user["name"],
            email=user["email"],
            phone=user["phone"],
            license_type=user["licence_type"],
            role_ids=[r["id"] for r in roles],
            role_names=[r["name"] for r in roles],
            tags=list(user["tags"] or []),
            hierarchy_node_id=user["hierarchy_node_id"],
            is_owner=bool(user["is_owner"]),
            mobile_verified=user["mobile_verified_at"] is not None,
            second_step_on=user["second_step_at"] is not None,
            second_step_required=role is not None
            or second_step.covers(user["second_step_rule"], user),
            must_change_password=password_expired(governance, user["password_changed_at"], now),
        ),
        tenant=MeTenant(id=tenant["id"], name=tenant["name"], code=tenant["code"]),
        companies=[
            CompanyRef(id=c["id"], name=c["name"], code=c["code"])
            for c in companies
            if c["id"] in visible
        ],
        entitlement=EntitlementOut(
            policy_capsules=ctx.access.capsules_payload(),
            policies=policies,
            flags={"ai": ai},
            action_plan_limit=None,
            user_flags={},
        ),
        get_started=me_get_started(ctx.access, tenant),
        governance=MeGovernance(**fields),
        announcements=announcements,
        billing=MeBilling(
            expires_at=plan["expires_at"] if plan else None,
            payment_state=plan["payment_state"] if plan else "ok",
            read_only=read_only(
                plan["expires_at"] if plan else None, now, plan["source"] if plan else None
            ),
            notice=renewal_notice(
                plan, owner=bool(user["is_owner"]), date_format=governance["date_format"], now=now
            ),
            trial=plan is not None and plan["source"] == TRIAL,
        ),
    )
