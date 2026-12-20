"""Public API v1: submitted audits (feature 011 T6; FR-011-12, 13; AC-011-01, 07; plan A11).

`GET /v1/audits` lists a tenant's submitted audits, newest submission first, paged by cursor,
with filters for the audit date, company, location, checklist and `updatedSince` for
incremental loads. Archived audits are listed with `archived: true`, so a copy kept elsewhere
can drop them. `GET /v1/audits/{id}` adds the answers shown for that audit (question, section,
answer, comment, score, failed) and the names of attached files; files are not served by the
API. `reporting:read` gives `audit:api:read`; a key limited to companies or locations sees
only audits there.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.access_grant import GrantCapsule
from getaudits_shared.checklist import Content, question_result, visible
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.field_types import CHOICE_TYPES
from getaudits_shared.ids import normalize_id
from getaudits_shared.public_api import Cursor, CursorPage, KeyGrant, PublicModel
from psycopg import sql

from getaudits_audits.access import capsule_sql
from getaudits_audits.answers import rating, values_of

router = APIRouter(tags=["audits"])
FEATURE = "feat:audits"
READ = "audit:api:read"
NOT_FOUND = "Audit not found"

COLUMNS = (
    "a.id, a.report_no, a.checklist_id, a.checklist_name, a.company_id, a.company_name,"
    " a.location_id, a.location_code, a.location_name, a.time_zone, a.auditor_id,"
    " a.auditor_name, a.audit_date, a.submitted_at, a.score, a.max_score, a.percentage,"
    " a.failed_count, a.archived, a.updated_at"
)


class PublicAuditSummary(PublicModel):
    id: str
    report_no: str
    checklist_id: str
    checklist_name: str
    company_id: str
    company_name: str
    location_id: str
    location_code: str
    location_name: str
    time_zone: str
    auditor_id: str
    auditor_name: str
    audit_date: date
    submitted_at: datetime
    score: float
    max_score: float
    percentage: float | None
    rating: Literal["good", "needs_improvement", "poor", "not_scored"]
    failed_count: int
    archived: bool
    updated_at: datetime


class PublicAnswer(PublicModel):
    question_id: str
    question: str
    section: str
    question_type: str
    answer: Any = None
    comment: str | None = None
    score: float | None = None
    max_score: float | None = None
    failed: bool = False
    not_applicable: bool = False


class PublicAttachment(PublicModel):
    question_id: str
    file_name: str
    kind: Literal["photo", "file"]
    content_type: str
    size: int


class PublicAudit(PublicAuditSummary):
    answers: list[PublicAnswer]
    attachments: list[PublicAttachment]


def _capsules(grant: Any) -> list[GrantCapsule]:
    found = [c for c in grant.capsules if READ in c.grants.get(FEATURE, ())]
    if not found:
        raise ApiError(403, "forbidden", "This API key does not have the permission for this")
    return found


def _scope(capsules: list[GrantCapsule]) -> sql.Composable:
    return sql.SQL("({})").format(sql.SQL(" OR ").join(capsule_sql(c, "a") for c in capsules))


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    percentage = None if row["percentage"] is None else float(row["percentage"])
    return {
        "id": row["id"],
        "report_no": row["report_no"],
        "checklist_id": row["checklist_id"],
        "checklist_name": row["checklist_name"],
        "company_id": row["company_id"],
        "company_name": row["company_name"],
        "location_id": row["location_id"],
        "location_code": row["location_code"],
        "location_name": row["location_name"],
        "time_zone": row["time_zone"],
        "auditor_id": row["auditor_id"],
        "auditor_name": row["auditor_name"],
        "audit_date": row["audit_date"],
        "submitted_at": row["submitted_at"],
        "score": float(row["score"]),
        "max_score": float(row["max_score"]),
        "percentage": percentage,
        "rating": rating(percentage),
        "failed_count": row["failed_count"],
        "archived": row["archived"],
        "updated_at": row["updated_at"],
    }


def answers_of(content: Content, stored: dict[str, Any]) -> list[PublicAnswer]:
    """One row per question shown for the answers, in reading order. Choice answers are the
    chosen options' labels; other answers are their values."""
    values = values_of(stored)
    out: list[PublicAnswer] = []
    for placed in visible(content, values):
        q = placed.question
        entry = stored.get(q.id) if isinstance(stored.get(q.id), dict) else {}
        value = entry.get("value")
        if q.type in CHOICE_TYPES and isinstance(value, list):
            labels = {o.id: o.label for o in q.options}  # type: ignore[union-attr]
            answer: Any = [labels[v] for v in value if v in labels]
        else:
            answer = value
        result = question_result(q, value, scoring=content.scoring)
        out.append(
            PublicAnswer(
                question_id=q.id,
                question=q.text,
                section=placed.section.title,
                question_type=q.type,
                answer=answer,
                comment=entry.get("note"),
                score=result.score,
                max_score=result.max_score,
                failed=result.failed,
                not_applicable=result.not_applicable,
            )
        )
    return out


def _transaction(request: Request, tenant_id: str):
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    return tenant_transaction(pool, tenant_id)


def _ids(values: list[str] | None, name: str) -> list[str]:
    out: list[str] = []
    for value in values or []:
        try:
            out.append(normalize_id(value))
        except ValueError:
            raise ApiError(422, "validation_error", f"{name} must be 32 character ids") from None
    return out


@router.get(
    "/audits",
    response_model=CursorPage[PublicAuditSummary],
    response_model_by_alias=True,
    summary="List submitted audits, newest submission first",
)
async def list_audits(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    company_id: Annotated[list[str] | None, Query(alias="companyId", max_length=200)] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId", max_length=200)] = None,
    checklist_id: Annotated[list[str] | None, Query(alias="checklistId", max_length=200)] = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicAuditSummary]:
    capsules = _capsules(grant)
    where: list[sql.Composable] = [sql.SQL("a.status = 2"), _scope(capsules)]
    params: list[Any] = []
    if date_from is not None:
        where.append(sql.SQL("a.audit_date >= %s"))
        params.append(date_from)
    if date_to is not None:
        where.append(sql.SQL("a.audit_date <= %s"))
        params.append(date_to)
    for column, values, name in (
        ("company_id", company_id, "companyId"),
        ("location_id", location_id, "locationId"),
        ("checklist_id", checklist_id, "checklistId"),
    ):
        ids = _ids(values, name)
        if ids:
            where.append(sql.SQL("{}::text = ANY(%s)").format(sql.Identifier("a", column)))
            params.append(ids)
    if updated_since is not None:
        where.append(sql.SQL("a.updated_at >= %s"))
        params.append(updated_since)
    if cursor.after is not None:
        submitted, row_id = cursor.after
        try:
            submitted_at = datetime.fromisoformat(submitted)
        except ValueError:
            raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
        where.append(sql.SQL("(a.submitted_at, a.id) < (%s, %s)"))
        params.extend([submitted_at, row_id])
    async with _transaction(request, grant.tenant_id) as cur:
        await cur.execute(
            sql.SQL(
                "SELECT {} FROM audits.audits a WHERE {}"
                " ORDER BY a.submitted_at DESC, a.id DESC LIMIT %s"
            ).format(sql.SQL(COLUMNS), sql.SQL(" AND ").join(where)),
            (*params, cursor.fetch),
        )
        rows = await cur.fetchall()
    return CursorPage[PublicAuditSummary].build(
        rows,
        cursor,
        lambda r: PublicAuditSummary(**_summary(r)),
        lambda r: r["submitted_at"].isoformat(),
        lambda r: r["id"],
    )


@router.get(
    "/audits/{audit_id}",
    response_model=PublicAudit,
    response_model_by_alias=True,
    summary="One submitted audit with its answers and the names of attached files",
)
async def get_audit(request: Request, grant: KeyGrant, audit_id: str) -> PublicAudit:
    capsules = _capsules(grant)
    try:
        wanted = normalize_id(audit_id)
    except ValueError:
        raise ApiError(404, "not_found", NOT_FOUND) from None
    async with _transaction(request, grant.tenant_id) as cur:
        await cur.execute(
            sql.SQL(
                "SELECT {}, a.answers, v.content FROM audits.audits a"
                " JOIN audits.checklist_versions v"
                " ON v.tenant_id = a.tenant_id AND v.version_id = a.version_id"
                " WHERE a.id = %s AND a.status = 2 AND {}"
            ).format(sql.SQL(COLUMNS), _scope(capsules)),
            (wanted,),
        )
        row = await cur.fetchone()
        if row is None:
            raise ApiError(404, "not_found", NOT_FOUND)
        await cur.execute(
            "SELECT question_id, file_name, kind, content_type, size FROM audits.attachments"
            " WHERE audit_id = %s AND state = 'stored' ORDER BY added_at, id",
            (wanted,),
        )
        files = await cur.fetchall()
    content = Content.model_validate(row["content"])
    return PublicAudit(
        **_summary(row),
        answers=answers_of(content, row["answers"]),
        attachments=[PublicAttachment(**f) for f in files],
    )
