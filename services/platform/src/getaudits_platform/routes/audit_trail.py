"""`GET /api/platform/audit-trail`, `/audit-trail/facets` and `/audit-trail/csv` (feature 009
T16; FR-009-21; AC-009-07; plan A11).

The trail holds every module's activity log rows (`getaudits_shared.trail`). It is read, filtered
and exported with the Audit trail row (configuration access: Full users), newest first. A name
comes from the row when the writer kept one, else from the person's current record. Exports hold
at most 50,000 rows and are themselves logged, so they show in the trail.
"""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.csvexport import csv_text
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id

from getaudits_platform.access import require_action
from getaudits_platform.context import request_context
from getaudits_platform.schemas.audit_trail import TrailEntry, TrailFacets, TrailPage

router = APIRouter(tags=["audit trail"])
FEATURE = "feat:audit_trail"
VIEW = "audit_trail:portal:view"
MAX_EXPORT_ROWS = 50_000
HEX = r"^[0-9a-f]{32}$"
NAME = r"^[a-z][a-z_]{0,30}$"
WORD = r"^[A-Za-z][A-Za-z0-9_.:-]{0,99}$"

UserQuery = Annotated[str | None, Query(alias="userId", pattern=HEX)]
ModuleQuery = Annotated[str | None, Query(pattern=NAME)]
TypeQuery = Annotated[str | None, Query(alias="recordType", pattern=WORD)]
ActionQuery = Annotated[str | None, Query(pattern=WORD)]
ReferenceQuery = Annotated[
    str | None, Query(min_length=1, max_length=100, description="Part of the record reference")
]
FromQuery = Annotated[datetime | None, Query(alias="from", description="From this time")]
ToQuery = Annotated[datetime | None, Query(alias="to", description="Before this time")]

COLUMNS = (
    ("at", "Time (UTC)"),
    ("user_name", "User"),
    ("module", "Module"),
    ("record_type", "Record type"),
    ("reference", "Record"),
    ("record_id", "Record id"),
    ("action", "Action"),
    ("changed", "Fields changed"),
)
SELECT = (
    "SELECT t.id, t.at, t.user_id, coalesce(t.user_name, u.name) AS user_name, t.module,"
    " t.record_type, t.record_id, t.reference, t.action, t.summary"
    " FROM platform.audit_trail t"
    " LEFT JOIN platform.users u ON u.tenant_id = t.tenant_id AND u.id = t.user_id"
)


def _aware(value: datetime | None, name: str) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ApiError(422, "invalid_time", f"{name} needs a time zone", {"field": name})
    return value


def _where(
    user_id: str | None,
    module: str | None,
    record_type: str | None,
    action: str | None,
    reference: str | None,
    start: datetime | None,
    end: datetime | None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    for column, value in (
        ("t.user_id", user_id),
        ("t.module", module),
        ("t.record_type", record_type),
        ("t.action", action),
    ):
        if value is not None:
            clauses.append(f"{column} = %s")
            params.append(value)
    if reference is not None:
        escaped = reference.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("t.reference ILIKE %s")
        params.append(f"%{escaped}%")
    if start is not None:
        clauses.append("t.at >= %s")
        params.append(_aware(start, "from"))
    if end is not None:
        clauses.append("t.at < %s")
        params.append(_aware(end, "to"))
    if start is not None and end is not None and end <= start:
        raise ApiError(422, "invalid_range", "The end of the range must be after its start")
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


@router.get(
    "/audit-trail",
    response_model=TrailPage,
    response_model_by_alias=True,
    summary="Changes across every module, newest first, with filters (FR-009-21)",
)
async def list_trail(
    request: Request,
    claims: Annotated[Claims, Depends(current_claims)],
    user_id: UserQuery = None,
    module: ModuleQuery = None,
    record_type: TypeQuery = None,
    action: ActionQuery = None,
    reference: ReferenceQuery = None,
    start: FromQuery = None,
    end: ToQuery = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> TrailPage:
    where, params = _where(user_id, module, record_type, action, reference, start, end)
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, VIEW)
        await ctx.cur.execute(f"SELECT count(*) AS n FROM platform.audit_trail t{where}", params)  # noqa: S608
        total = (await ctx.cur.fetchone())["n"]
        await ctx.cur.execute(
            f"{SELECT}{where} ORDER BY t.at DESC, t.id DESC LIMIT %s OFFSET %s",
            [*params, size, (page - 1) * size],
        )
        rows = await ctx.cur.fetchall()
    return TrailPage(
        items=[TrailEntry(**r) for r in rows],
        total=total,
        total_pages=-(-total // size),
        page=page,
        size=size,
    )


@router.get(
    "/audit-trail/facets",
    response_model=TrailFacets,
    response_model_by_alias=True,
    summary="The modules, record types and actions in the trail, for its filters",
)
async def trail_facets(
    request: Request, claims: Annotated[Claims, Depends(current_claims)]
) -> TrailFacets:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, VIEW)
        found: dict[str, list[str]] = {}
        for column in ("module", "record_type", "action"):
            await ctx.cur.execute(
                f"SELECT DISTINCT {column} AS v FROM platform.audit_trail ORDER BY 1"  # noqa: S608
            )
            found[column] = [r["v"] for r in await ctx.cur.fetchall()]
    return TrailFacets(
        modules=found["module"], record_types=found["record_type"], actions=found["action"]
    )


@router.get(
    "/audit-trail/csv",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}, "description": "The filtered trail as CSV"}},
    summary="Download the filtered trail as CSV, at most 50,000 rows (FR-009-21)",
)
async def export_trail(
    request: Request,
    claims: Annotated[Claims, Depends(current_claims)],
    user_id: UserQuery = None,
    module: ModuleQuery = None,
    record_type: TypeQuery = None,
    action: ActionQuery = None,
    reference: ReferenceQuery = None,
    start: FromQuery = None,
    end: ToQuery = None,
) -> StreamingResponse:
    where, params = _where(user_id, module, record_type, action, reference, start, end)
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, VIEW)
        await ctx.cur.execute(
            f"{SELECT}{where} ORDER BY t.at DESC, t.id DESC LIMIT %s",
            [*params, MAX_EXPORT_ROWS + 1],
        )
        rows = await ctx.cur.fetchall()
        if len(rows) > MAX_EXPORT_ROWS:
            raise ApiError(
                422,
                "export_too_large",
                f"An export holds at most {MAX_EXPORT_ROWS:,} rows and this filter has more. "
                "Narrow the filter.",
            )
        filters = {
            "userId": user_id,
            "module": module,
            "recordType": record_type,
            "action": action,
            "reference": reference,
            "from": start.isoformat() if start else None,
            "to": end.isoformat() if end else None,
        }
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user["id"],
            action="export",
            entity_type="audit_trail_export",
            entity_id=new_id(),
            before=None,
            after={"rows": len(rows), "filters": {k: v for k, v in filters.items() if v}},
            request_id=ctx.request_id,
        )
    out = [
        {
            **r,
            "at": r["at"].isoformat(),
            "user_name": r["user_name"] or ("System" if r["user_id"] is None else r["user_id"]),
            "changed": ", ".join(r["summary"]),
        }
        for r in rows
    ]
    lines = csv_text(COLUMNS, out, limit=MAX_EXPORT_ROWS)
    return StreamingResponse(
        (line.encode("utf-8") for line in lines),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit-trail.csv"'},
    )
