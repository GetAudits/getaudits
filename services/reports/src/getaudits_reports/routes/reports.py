"""The report of one submitted audit as JSON (006 T19; FR-006-25; plan A15; BR-006-05).

`GET /reports/{audit_id}` needs `report:portal:view` on a capsule covering the audit's company,
location and checklist. An audit that was never submitted is 404; one that was reopened or
archived since is 409 `report_withdrawn` until it is submitted again or restored.

T20 (FR-006-26; plan A17): `GET /reports/{audit_id}/pdf` answers a 5-minute link to the current
PDF; `POST /reports/{audit_id}/link` answers a link valid 7 days that anyone holding it may open,
`GET /files/{token}`, which redirects to a fresh 5-minute link while the report is current.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from getaudits_shared.blobs import LINK_SECONDS
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from getaudits_reports import links
from getaudits_reports.access import VIEW, Context, ReportsContext, path_id
from getaudits_reports.internal import Audits, Platform
from getaudits_reports.model import ReportModel, build_report

router = APIRouter(tags=["reports"])
PENDING = "The PDF is being made; try again in a moment"
API_PREFIX = "/api/reports"
LINK_TTL = timedelta(seconds=LINK_SECONDS)


class LinkOut(BaseModel):
    """A link to the PDF and when it stops working."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    url: str
    expires_at: datetime


WITHDRAWN = "This audit was reopened or archived; its report returns when it is submitted again"


async def _current_copy(ctx: ReportsContext, audit_id: str) -> dict:
    """The current copy of an audit the caller may see; 404, 403 or 409 otherwise."""
    ctx.require(VIEW)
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
    return copy


async def _current_pdf(cur, audit_id: str) -> dict:
    await cur.execute(
        "SELECT version, storage_key FROM reports.reports WHERE audit_id = %s AND NOT withdrawn"
        " ORDER BY version DESC LIMIT 1",
        (audit_id,),
    )
    row = await cur.fetchone()
    if row is None:
        raise ApiError(404, "report_pending", PENDING)
    return row


def _store(request: Request):
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "storage_unavailable", "The report store is not configured")
    return store


@router.get(
    "/reports/{audit_id}",
    response_model=ReportModel,
    response_model_by_alias=True,
    summary="The report of a submitted audit (FR-006-25)",
)
async def get_report(audit_id: str, ctx: Context, request: Request) -> ReportModel:
    copy = await _current_copy(ctx, path_id(audit_id))
    audit_id = copy["audit_id"]
    state = request.app.state
    read = await Audits(state.audits).submitted_audit(ctx.tenant_id, audit_id)
    if read is None:
        # The copy has not caught up with a reopen or archive yet: the audits service decides.
        raise ApiError(409, "report_withdrawn", WITHDRAWN)
    place = await Platform(state.platform).place(ctx.tenant_id, copy["location_id"])
    return await build_report(ctx.cur, copy, read, place)


@router.get(
    "/reports/{audit_id}/pdf",
    response_model=LinkOut,
    response_model_by_alias=True,
    summary="A 5-minute link to the report PDF (FR-006-26)",
)
async def pdf_link(audit_id: str, ctx: Context, request: Request) -> LinkOut:
    copy = await _current_copy(ctx, path_id(audit_id))
    pdf = await _current_pdf(ctx.cur, copy["audit_id"])
    url = _store(request).link(pdf["storage_key"], f"{copy['report_no']}.pdf", "application/pdf")
    return LinkOut(url=url, expires_at=ctx.now + LINK_TTL)


@router.post(
    "/reports/{audit_id}/link",
    response_model=LinkOut,
    response_model_by_alias=True,
    summary="A link to the report PDF valid 7 days, to share (plan A17)",
)
async def share_link(audit_id: str, ctx: Context, request: Request) -> LinkOut:
    copy = await _current_copy(ctx, path_id(audit_id))
    pdf = await _current_pdf(ctx.cur, copy["audit_id"])
    key = request.app.state.link_key
    if key is None:
        raise ApiError(503, "links_unavailable", "Report links are not configured")
    token, expires = links.sign(key, ctx.tenant_id, copy["audit_id"], pdf["version"], ctx.now)
    return LinkOut(url=f"{API_PREFIX}/files/{token}", expires_at=expires)


public = APIRouter(tags=["reports"])


@public.get(
    "/files/{token}",
    status_code=302,
    response_class=RedirectResponse,
    summary="Open a shared report link: a redirect to a 5-minute link to the PDF (plan A17)",
)
async def open_link(token: str, request: Request) -> RedirectResponse:
    state = request.app.state
    if state.link_key is None:
        raise ApiError(503, "links_unavailable", "Report links are not configured")
    try:
        tenant_id, audit_id, version = links.verify(state.link_key, token, state.clock())
    except links.LinkError as exc:
        if exc.code == "link_expired":
            raise ApiError(410, "link_expired", "This report link has expired") from exc
        raise ApiError(404, "not_found", "Report not found") from exc
    async with tenant_transaction(state.pool, tenant_id) as cur:
        await cur.execute(
            "SELECT r.submitted_at, c.withdrawn, c.report_no FROM reports.reports r"
            " JOIN reports.audit_results c ON c.tenant_id = r.tenant_id AND c.audit_id = r.audit_id"
            " WHERE r.audit_id = %s AND r.version = %s",
            (audit_id, version),
        )
        linked = await cur.fetchone()
        if linked is None:
            raise ApiError(404, "not_found", "Report not found")
        # The newest PDF of the same submission: new settings make a new version (T21), a
        # reopen withdraws them all and the next submission is another one.
        await cur.execute(
            "SELECT storage_key FROM reports.reports WHERE audit_id = %s AND NOT withdrawn"
            " AND version >= %s AND submitted_at IS NOT DISTINCT FROM %s"
            " ORDER BY version DESC LIMIT 1",
            (audit_id, version, linked["submitted_at"]),
        )
        row = await cur.fetchone()
    if linked["withdrawn"] or row is None:
        raise ApiError(410, "report_withdrawn", WITHDRAWN)
    row = {**row, "report_no": linked["report_no"]}
    url = _store(request).link(row["storage_key"], f"{row['report_no']}.pdf", "application/pdf")
    return RedirectResponse(url, status_code=302)
