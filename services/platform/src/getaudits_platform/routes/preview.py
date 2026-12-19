"""Access preview (feature 002 T7; FR-002-29; AC-002-15; plan A16). Read only; nothing is saved.

For each subject (up to 5 users or 5 permission sets), each active company and each catalogue
row that can be granted, the level is the highest that any of the subject's sets covering that
company grants. A level above the viewer's own for the same company and row shows as "outside",
so the preview never reveals access the viewer does not hold.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.entitlement import Entitlement
from getaudits_shared.errors import ApiError

from getaudits_platform.access import check_company_header, require_action
from getaudits_platform.context import request_context
from getaudits_platform.entitlements import (
    active_companies,
    build_entitlement,
    load_user_entitlement,
)
from getaudits_platform.features import CATALOGUE, LEVELS, actions_for
from getaudits_platform.policy_payload import with_dynamic
from getaudits_platform.repo import access as repo
from getaudits_platform.schemas.access import (
    PreviewCompany,
    PreviewIn,
    PreviewOut,
    PreviewRow,
    PreviewSubject,
)

router = APIRouter(tags=["access preview"])
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]
ROWS = [row for row in CATALOGUE if not row.coming_soon]


def _level(entitlement: Entitlement, feature_row, company: dict[str, Any]) -> str:
    best = 0
    for capsule in entitlement.capsules:
        if not capsule.covers_company(company["id"], company["location_ids"]):
            continue
        held = capsule.grants.get(feature_row.feature, frozenset())
        for rank, level in enumerate(LEVELS):
            if rank > best and actions_for(feature_row, level) <= held:
                best = rank
    return LEVELS[best]


def _companies(
    subject: Entitlement, viewer: Entitlement, unmasked: bool, companies: list[dict[str, Any]]
) -> list[PreviewCompany]:
    out = []
    for company in companies:
        rows = []
        for feature_row in ROWS:
            level = _level(subject, feature_row, company)
            if not unmasked:
                mine = _level(viewer, feature_row, company)
                if LEVELS.index(level) > LEVELS.index(mine):
                    level = "outside"
            rows.append(
                PreviewRow(feature=feature_row.feature, label=feature_row.label, level=level)
            )
        out.append(
            PreviewCompany(company_id=company["id"], company_name=company["name"], rows=rows)
        )
    return out


@router.post("/access-preview", response_model=PreviewOut, summary="Compare effective access")
async def access_preview(
    request: Request, claims: ClaimsDep, body: PreviewIn, x_company_id: CompanyHeader = None
) -> PreviewOut:
    if bool(body.user_ids) == bool(body.policy_ids):
        raise ApiError(422, "invalid_preview", "Choose up to 5 users or up to 5 permission sets")
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        subjects: list[tuple[str, str, str, str, Entitlement]] = []
        if body.user_ids:
            require_action(ctx.access, "feat:users", "user:portal:view")
            for user_id in dict.fromkeys(body.user_ids):
                await ctx.cur.execute(
                    "SELECT id, name, licence_type FROM platform.users WHERE id = %s", (user_id,)
                )
                user = await ctx.cur.fetchone()
                if user is None:
                    raise ApiError(404, "not_found", "User not found")
                access = await load_user_entitlement(ctx.cur, user)
                subjects.append(
                    (user["id"], user["name"], "user", user["licence_type"], access.entitlement)
                )
        else:
            require_action(ctx.access, "feat:policies", "policy:portal:view")
            for policy_id in dict.fromkeys(body.policy_ids):
                row = await repo.get_policy(ctx.cur, policy_id)
                if row is None:
                    raise ApiError(404, "not_found", "Permission set not found")
                built = build_entitlement(row["licence_type"], [await with_dynamic(ctx.cur, row)])
                subjects.append(
                    (row["id"], row["name"], "policy", row["licence_type"], built.entitlement)
                )
        companies = await active_companies(ctx.cur)
        viewer = ctx.access.entitlement
        unmasked = bool(ctx.user["is_owner"])
    return PreviewOut(
        subjects=[
            PreviewSubject(
                id=sid,
                name=name,
                kind=kind,
                licence_type=tier,
                companies=_companies(entitlement, viewer, unmasked, companies),
            )
            for sid, name, kind, tier, entitlement in subjects
        ]
    )
