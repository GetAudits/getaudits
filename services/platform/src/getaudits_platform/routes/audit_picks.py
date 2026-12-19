"""What an audit's starter may pick, and the setup fields to fill (005 T4; FR-005-02 to 04;
plan A8).

The start screen's users hold audits access, not necessarily location, user or association
view access, so these reads are gated on `audit:portal:create` and return only what the
caller may use. The checklist list itself comes from the forms service; availability rules
from associations come from here and the remote applies them (002 FR-002-43).
"""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import normalize_id

from getaudits_platform.context import request_context
from getaudits_platform.routes.users import ClaimsDep
from getaudits_platform.schemas.audit_picks import (
    AuditPicksOut,
    AuditSetupOut,
    AvailabilityRule,
    SetupField,
)
from getaudits_platform.schemas.schedule_picks import PickLocation, PickPerson

router = APIRouter(tags=["audits"])

AUDITS = "feat:audits"
CREATE = "audit:portal:create"
OTHERS = "audit:portal:others"


def _id(value: str, field: str, code: str = "invalid_id") -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(422, code, f"{field} must be a 32-character id", {"field": field}) from exc


def _starters(ctx):
    capsules = [c for c in ctx.access.entitlement.capsules if c.grants_action(AUDITS, CREATE)]
    if not capsules:
        raise ApiError(403, "forbidden", f"Not allowed: {CREATE}")
    return capsules


@router.get(
    "/audit-picks",
    response_model=AuditPicksOut,
    response_model_by_alias=True,
    summary="Locations, people and checklist availability for starting an audit (FR-005-02)",
)
async def audit_picks(
    request: Request,
    claims: ClaimsDep,
    company_id: Annotated[str, Query(alias="companyId")],
) -> AuditPicksOut:
    company = _id(company_id, "companyId", "invalid_company")
    async with request_context(request, claims) as ctx:
        capsules = _starters(ctx)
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
        # Naming another auditor needs `others` (FR-005-03, FR-005-31).
        others = any(c.grants_action(AUDITS, OTHERS) for c in capsules)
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
        await ctx.cur.execute(
            "SELECT id, checklist_ids, checklist_department_ids, checklist_tag_ids, company_id,"
            " location_ids FROM platform.associations"
            " WHERE status = 1 AND applies_to IN ('locations', 'all')"
            " AND (company_id IS NULL OR company_id::text = %s) ORDER BY id",
            (company,),
        )
        rules = [
            AvailabilityRule(
                id=r["id"],
                checklist_ids=list(r["checklist_ids"] or []),
                department_ids=list(r["checklist_department_ids"] or []),
                tag_ids=list(r["checklist_tag_ids"] or []),
                company_id=r["company_id"],
                location_ids=list(r["location_ids"] or []),
            )
            for r in await ctx.cur.fetchall()
        ]
    return AuditPicksOut(locations=locations, users=people, rules=rules)


@router.get(
    "/audit-setup",
    response_model=AuditSetupOut,
    response_model_by_alias=True,
    summary="Custom fields associations attach to a checklist and location (FR-005-04)",
)
async def audit_setup(
    request: Request,
    claims: ClaimsDep,
    checklist_id: Annotated[str, Query(alias="checklistId")],
    location_id: Annotated[str, Query(alias="locationId")],
    department_ids: Annotated[list[str] | None, Query(alias="departmentIds")] = None,
    tag_ids: Annotated[list[str] | None, Query(alias="tagIds")] = None,
) -> AuditSetupOut:
    checklist = _id(checklist_id, "checklistId")
    location = _id(location_id, "locationId")
    departments = [_id(d, "departmentIds") for d in department_ids or []]
    tags = [_id(t, "tagIds") for t in tag_ids or []]
    async with request_context(request, claims) as ctx:
        capsules = _starters(ctx)
        await ctx.cur.execute(
            "SELECT company_id FROM platform.locations WHERE status = 1 AND id::text = %s",
            (location,),
        )
        row = await ctx.cur.fetchone()
        if row is None or not any(c.covers_location(row["company_id"], location) for c in capsules):
            raise ApiError(404, "location_not_found", "Location not found")
        await ctx.cur.execute(
            "SELECT DISTINCT f.id, f.field_name, f.display_name, f.field_type, f.options,"
            " f.default_value, f.mandatory FROM platform.associations a"
            " JOIN platform.custom_fields f ON f.id = ANY (a.custom_field_ids)"
            " WHERE a.status = 1 AND f.status = 1 AND a.applies_to IN ('custom_fields', 'all')"
            " AND (a.company_id IS NULL OR a.company_id = %s)"
            " AND (cardinality(a.location_ids) = 0 OR %s = ANY (a.location_ids))"
            " AND (%s = ANY (a.checklist_ids) OR a.checklist_department_ids::text[] && %s::text[]"
            " OR a.checklist_tag_ids::text[] && %s::text[])"
            " ORDER BY f.field_name, f.id",
            (row["company_id"], location, checklist, departments, tags),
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
    return AuditSetupOut(fields=fields)
