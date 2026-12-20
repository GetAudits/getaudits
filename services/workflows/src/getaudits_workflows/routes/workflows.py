"""Workflows: list, read, create, edit, archive and restore (009 T2; FR-009-01, 02; BR-009-02).

A workflow names its kind (audit or action), its scope (companies, locations, checklists,
departments, submitters' roles; empty means all), its conditions (all must hold) and a chain of
1 to 5 approval levels. Editing replaces the whole workflow and bumps its version; approvals
already running keep the chain they started with (BR-009-02). Nothing is deleted: archive and
restore. Every change writes the activity log.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal

import psycopg
from fastapi import APIRouter, Query
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic.alias_generators import to_camel

from getaudits_workflows.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    VIEW,
    Context,
    Scope,
    WorkflowsContext,
    path_id,
)

router = APIRouter(tags=["workflows"])

Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Kind = Literal["audit", "action"]
ACTIVE, ARCHIVED = 1, 2
SCHEMA = "workflows"


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class LevelIn(_Model):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    approver_user_ids: list[Hex] = Field(default_factory=list, max_length=50)
    approver_role_ids: list[Hex] = Field(default_factory=list, max_length=20)
    submitter_manager: bool = False
    mode: Literal["one", "all"] = "one"
    due_hours: int = Field(ge=1, le=720)
    require_signature: bool = False

    @model_validator(mode="after")
    def _has_approvers(self) -> LevelIn:
        if not (self.approver_user_ids or self.approver_role_ids or self.submitter_manager):
            raise ValueError("A level needs at least one approver")
        return self


class WorkflowIn(_Model):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    kind: Kind
    company_ids: list[Hex] = Field(default_factory=list, max_length=500)
    location_ids: list[Hex] = Field(default_factory=list, max_length=500)
    checklist_ids: list[Hex] = Field(default_factory=list, max_length=500)
    department_ids: list[Hex] = Field(default_factory=list, max_length=500)
    submitter_role_ids: list[Hex] = Field(default_factory=list, max_length=100)
    score_below: Decimal | None = Field(default=None, gt=0, le=100, max_digits=5, decimal_places=2)
    any_failed: bool = False
    priorities: list[Label] = Field(default_factory=list, max_length=50)
    action_types: list[Label] = Field(default_factory=list, max_length=50)
    levels: list[LevelIn] = Field(min_length=1, max_length=5)
    # Required on edit: the version the editor started from.
    version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _conditions_fit_the_kind(self) -> WorkflowIn:
        if self.kind == "audit" and (self.priorities or self.action_types):
            raise ValueError("Priority and action type conditions are for action workflows")
        if self.kind == "action" and (self.score_below is not None or self.any_failed):
            raise ValueError("Score and failed answer conditions are for audit workflows")
        return self

    def scope(self) -> Scope:
        return Scope(
            tuple(self.company_ids),
            tuple(self.location_ids),
            tuple(self.checklist_ids),
            tuple(self.department_ids),
        )


class LevelOut(_Model):
    position: int
    approver_user_ids: list[str]
    approver_role_ids: list[str]
    submitter_manager: bool
    mode: Literal["one", "all"]
    due_hours: int
    require_signature: bool


class WorkflowOut(_Model):
    id: str
    kind: Kind
    name: str
    company_ids: list[str]
    location_ids: list[str]
    checklist_ids: list[str]
    department_ids: list[str]
    submitter_role_ids: list[str]
    score_below: float | None
    any_failed: bool
    priorities: list[str]
    action_types: list[str]
    levels: list[LevelOut]
    status: Literal["active", "archived"]
    version: int
    pending_count: int
    created_by_name: str | None
    created_at: str
    updated_by_name: str | None
    updated_at: str
    archived_at: str | None


def _scope_of(row: dict[str, Any]) -> Scope:
    return Scope(
        tuple(row["company_ids"]),
        tuple(row["location_ids"]),
        tuple(row["checklist_ids"]),
        tuple(row["department_ids"]),
    )


def _iso(value: Any) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value is not None else None


def level_outs(levels: list[dict[str, Any]]) -> list[LevelOut]:
    return [LevelOut(position=i, **lvl) for i, lvl in enumerate(levels, start=1)]


def _levels_json(body: WorkflowIn) -> list[dict[str, Any]]:
    """The chain as stored: each level's approvers sorted, without duplicates."""
    return [
        {
            "approver_user_ids": sorted(set(level.approver_user_ids)),
            "approver_role_ids": sorted(set(level.approver_role_ids)),
            "submitter_manager": level.submitter_manager,
            "mode": level.mode,
            "due_hours": level.due_hours,
            "require_signature": level.require_signature,
        }
        for level in body.levels
    ]


async def _pending(ctx: WorkflowsContext, ids: list[str]) -> dict[str, int]:
    if not ids:
        return {}
    await ctx.cur.execute(
        "SELECT workflow_id, count(*) AS n FROM workflows.approvals"
        " WHERE workflow_id = ANY(%s) AND status = 'pending' GROUP BY workflow_id",
        (ids,),
    )
    return {r["workflow_id"]: r["n"] for r in await ctx.cur.fetchall()}


async def _outs(ctx: WorkflowsContext, rows: list[dict[str, Any]]) -> list[WorkflowOut]:
    pending = await _pending(ctx, [r["id"] for r in rows])
    return [
        WorkflowOut(
            id=r["id"],
            kind=r["kind"],
            name=r["name"],
            company_ids=list(r["company_ids"]),
            location_ids=list(r["location_ids"]),
            checklist_ids=list(r["checklist_ids"]),
            department_ids=list(r["department_ids"]),
            submitter_role_ids=list(r["submitter_role_ids"]),
            score_below=float(r["score_below"]) if r["score_below"] is not None else None,
            any_failed=r["any_failed"],
            priorities=list(r["priorities"]),
            action_types=list(r["action_types"]),
            levels=level_outs(r["levels"]),
            status="active" if r["status"] == ACTIVE else "archived",
            version=r["version"],
            pending_count=pending.get(r["id"], 0),
            created_by_name=r["created_by_name"],
            created_at=_iso(r["created_at"]) or "",
            updated_by_name=r["updated_by_name"],
            updated_at=_iso(r["updated_at"]) or "",
            archived_at=_iso(r["archived_at"]),
        )
        for r in rows
    ]


async def _load(
    ctx: WorkflowsContext, workflow_id: str, action: str, *, lock: bool = False
) -> dict[str, Any]:
    """The workflow if the caller may act on it: 404 when missing, 403 when out of reach."""
    wid = path_id(workflow_id)
    ctx.require(action)
    await ctx.cur.execute(
        sql.SQL("SELECT * FROM workflows.workflows WHERE id = %s")
        + (sql.SQL(" FOR UPDATE") if lock else sql.SQL("")),
        (wid,),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Workflow not found")
    if not ctx.can_reach(action, _scope_of(row)):
        raise ApiError(403, "out_of_scope", "This workflow is outside your access")
    return row


def _snapshot(row: dict[str, Any], levels: list[LevelOut]) -> dict[str, Any]:
    """What the activity log keeps of a workflow: its fields and chain, ids only."""
    keep = (
        "name",
        "kind",
        "company_ids",
        "location_ids",
        "checklist_ids",
        "department_ids",
        "submitter_role_ids",
        "any_failed",
        "priorities",
        "action_types",
        "status",
        "version",
    )
    out: dict[str, Any] = {
        k: row[k] if not isinstance(row[k], list) else list(row[k]) for k in keep
    }
    out["score_below"] = float(row["score_below"]) if row["score_below"] is not None else None
    out["levels"] = [lvl.model_dump(by_alias=True) for lvl in levels]
    return out


async def _log(
    ctx: WorkflowsContext,
    action: str,
    workflow_id: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.grant.user_id,
        action=action,
        entity_type="workflow",
        entity_id=workflow_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema=SCHEMA,
        user_name=ctx.grant.user_name,
    )


def _labels(values: list[str]) -> list[str]:
    """Labels match case-insensitively, so keep the first spelling of each, in order."""
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value.casefold() not in seen:
            seen.add(value.casefold())
            out.append(value)
    return out


def _fields(body: WorkflowIn) -> tuple[Any, ...]:
    return (
        body.name,
        sorted(set(body.company_ids)),
        sorted(set(body.location_ids)),
        sorted(set(body.checklist_ids)),
        sorted(set(body.department_ids)),
        sorted(set(body.submitter_role_ids)),
        body.score_below,
        body.any_failed,
        _labels(body.priorities),
        _labels(body.action_types),
        Jsonb(_levels_json(body)),
    )


def _name_taken(exc: psycopg.errors.UniqueViolation) -> ApiError:
    if exc.diag.constraint_name == "workflows_active_name":
        return ApiError(
            409,
            "name_taken",
            "Another active workflow of this kind has this name",
            {"name": "Another active workflow of this kind has this name"},
        )
    raise exc


@router.get(
    "/workflows",
    response_model=Page[WorkflowOut],
    response_model_by_alias=True,
    summary="List workflows of a kind, active or archived",
)
async def list_workflows(
    ctx: Context,
    params: Annotated[PageParams, Query()],
    kind: Kind = "audit",
    status: Literal["active", "archived"] = "active",
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> Page[WorkflowOut]:
    ctx.require(VIEW)
    query = "SELECT * FROM workflows.workflows WHERE kind = %s AND status = %s"
    args: list[Any] = [kind, ACTIVE if status == "active" else ARCHIVED]
    if search and search.strip():
        query += " AND name ILIKE %s"
        # A literal match: backslash, % and _ are escaped (CodeAnt on #404).
        text = search.strip().replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
        args.append(f"%{text}%")
    await ctx.cur.execute(query + " ORDER BY lower(name), id", tuple(args))
    # Reach depends on each capsule, so it is applied here; a tenant has few workflows.
    rows = [r for r in await ctx.cur.fetchall() if ctx.can_reach(VIEW, _scope_of(r))]
    page = rows[params.offset : params.offset + params.size]
    return Page[WorkflowOut].build(await _outs(ctx, page), len(rows), params)


@router.get(
    "/workflows/{workflow_id}",
    response_model=WorkflowOut,
    response_model_by_alias=True,
    summary="Get a workflow",
)
async def get_workflow(ctx: Context, workflow_id: str) -> WorkflowOut:
    row = await _load(ctx, workflow_id, VIEW)
    return (await _outs(ctx, [row]))[0]


@router.post(
    "/workflows",
    response_model=WorkflowOut,
    response_model_by_alias=True,
    status_code=201,
    summary="Create a workflow",
)
async def create_workflow(ctx: Context, body: WorkflowIn) -> WorkflowOut:
    ctx.require_reach(CREATE, body.scope())
    workflow_id = new_id()
    try:
        await ctx.cur.execute("SAVEPOINT create_workflow")
        await ctx.cur.execute(
            "INSERT INTO workflows.workflows (tenant_id, id, kind, name, company_ids,"
            " location_ids, checklist_ids, department_ids, submitter_role_ids, score_below,"
            " any_failed, priorities, action_types, levels, created_by, created_by_name,"
            " created_at, updated_by, updated_by_name, updated_at) VALUES (%s, %s, %s, %s, %s,"
            " %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                ctx.tenant_id,
                workflow_id,
                body.kind,
                *_fields(body),
                ctx.grant.user_id,
                ctx.grant.user_name,
                ctx.now,
                ctx.grant.user_id,
                ctx.grant.user_name,
                ctx.now,
            ),
        )
    except psycopg.errors.UniqueViolation as exc:
        await ctx.cur.execute("ROLLBACK TO SAVEPOINT create_workflow")
        raise _name_taken(exc) from exc
    row = await _load(ctx, workflow_id, CREATE)
    out = (await _outs(ctx, [row]))[0]
    await _log(ctx, "create", workflow_id, None, _snapshot(row, out.levels))
    return out


@router.put(
    "/workflows/{workflow_id}",
    response_model=WorkflowOut,
    response_model_by_alias=True,
    summary="Replace a workflow; running approvals keep their chain (BR-009-02)",
)
async def edit_workflow(ctx: Context, workflow_id: str, body: WorkflowIn) -> WorkflowOut:
    before = await _load(ctx, workflow_id, EDIT, lock=True)
    if before["status"] != ACTIVE:
        raise ApiError(409, "workflow_archived", "Restore the workflow before editing it")
    if body.version is None:
        raise ApiError(
            422, "version_required", "Send the version you edited", {"version": "Required"}
        )
    if body.version != before["version"]:
        raise ApiError(
            409, "version_conflict", "Someone else changed this workflow; reload and try again"
        )
    if body.kind != before["kind"]:
        raise ApiError(422, "kind_fixed", "A workflow's kind cannot change", {"kind": "Fixed"})
    ctx.require_reach(EDIT, body.scope())
    before_out = (await _outs(ctx, [before]))[0]
    try:
        await ctx.cur.execute("SAVEPOINT edit_workflow")
        await ctx.cur.execute(
            "UPDATE workflows.workflows SET name = %s, company_ids = %s, location_ids = %s,"
            " checklist_ids = %s, department_ids = %s, submitter_role_ids = %s,"
            " score_below = %s, any_failed = %s, priorities = %s, action_types = %s,"
            " levels = %s, version = version + 1, updated_by = %s, updated_by_name = %s,"
            " updated_at = %s"
            " WHERE id = %s",
            (*_fields(body), ctx.grant.user_id, ctx.grant.user_name, ctx.now, before["id"]),
        )
    except psycopg.errors.UniqueViolation as exc:
        await ctx.cur.execute("ROLLBACK TO SAVEPOINT edit_workflow")
        raise _name_taken(exc) from exc
    row = await _load(ctx, before["id"], EDIT)
    out = (await _outs(ctx, [row]))[0]
    await _log(
        ctx, "update", row["id"], _snapshot(before, before_out.levels), _snapshot(row, out.levels)
    )
    return out


async def _set_status(ctx: WorkflowsContext, workflow_id: str, archive: bool) -> WorkflowOut:
    before = await _load(ctx, workflow_id, ARCHIVE, lock=True)
    if archive and before["status"] == ARCHIVED:
        raise ApiError(409, "already_archived", "This workflow is already archived")
    if not archive and before["status"] == ACTIVE:
        raise ApiError(409, "not_archived", "This workflow is not archived")
    try:
        await ctx.cur.execute("SAVEPOINT workflow_status")
        await ctx.cur.execute(
            "UPDATE workflows.workflows SET status = %s, archived_at = %s, version = version + 1,"
            " updated_by = %s, updated_by_name = %s, updated_at = %s WHERE id = %s",
            (
                ARCHIVED if archive else ACTIVE,
                ctx.now if archive else None,
                ctx.grant.user_id,
                ctx.grant.user_name,
                ctx.now,
                before["id"],
            ),
        )
    except psycopg.errors.UniqueViolation as exc:
        await ctx.cur.execute("ROLLBACK TO SAVEPOINT workflow_status")
        raise _name_taken(exc) from exc
    row = await _load(ctx, before["id"], ARCHIVE)
    out = (await _outs(ctx, [row]))[0]
    await _log(
        ctx,
        "archive" if archive else "restore",
        row["id"],
        {"status": "active" if archive else "archived"},
        {"status": "archived" if archive else "active"},
    )
    return out


@router.post(
    "/workflows/{workflow_id}/archive",
    response_model=WorkflowOut,
    response_model_by_alias=True,
    summary="Archive a workflow; running approvals carry on (BR-009-02)",
)
async def archive_workflow(ctx: Context, workflow_id: str) -> WorkflowOut:
    return await _set_status(ctx, workflow_id, archive=True)


@router.post(
    "/workflows/{workflow_id}/restore",
    response_model=WorkflowOut,
    response_model_by_alias=True,
    summary="Restore an archived workflow",
)
async def restore_workflow(ctx: Context, workflow_id: str) -> WorkflowOut:
    return await _set_status(ctx, workflow_id, archive=False)
