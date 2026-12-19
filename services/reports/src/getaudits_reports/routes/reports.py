"""The report of one submitted audit as JSON (006 T19; FR-006-25; plan A15; BR-006-05).

`GET /reports/{audit_id}` needs `report:portal:view` on a capsule covering the audit's company,
location and checklist. An audit that was never submitted is 404; one that was reopened or
archived since is 409 `report_withdrawn` until it is submitted again or restored.
"""

from fastapi import APIRouter, Request
from getaudits_shared.errors import ApiError

from getaudits_reports.access import VIEW, Context, path_id
from getaudits_reports.internal import Audits, Platform
from getaudits_reports.model import ReportModel, build_report

router = APIRouter(tags=["reports"])

WITHDRAWN = "This audit was reopened or archived; its report returns when it is submitted again"


@router.get(
    "/reports/{audit_id}",
    response_model=ReportModel,
    response_model_by_alias=True,
    summary="The report of a submitted audit (FR-006-25)",
)
async def get_report(audit_id: str, ctx: Context, request: Request) -> ReportModel:
    ctx.require(VIEW)
    audit_id = path_id(audit_id)
    await ctx.cur.execute("SELECT * FROM reports.audit_results WHERE audit_id = %s", (audit_id,))
    copy = await ctx.cur.fetchone()
    if copy is None:
        raise ApiError(404, "not_found", "Report not found")
    ctx.require_covered(
        VIEW,
        copy["company_id"],
        copy["location_id"],
        copy["checklist_id"],
        list(copy["department_ids"]),
    )
    if copy["withdrawn"]:
        raise ApiError(409, "report_withdrawn", WITHDRAWN)
    state = request.app.state
    read = await Audits(state.audits).submitted_audit(ctx.tenant_id, audit_id)
    if read is None:
        # The copy has not caught up with a reopen or archive yet: the audits service decides.
        raise ApiError(409, "report_withdrawn", WITHDRAWN)
    place = await Platform(state.platform).place(ctx.tenant_id, copy["location_id"])
    return await build_report(ctx.cur, copy, read, place)
