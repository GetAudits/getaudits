"""Approvals: the pending list, one approval, signatures and decisions (009 T3; FR-009-05, 06;
BR-009-01; AC-009-01 to 03; plan A4, A5).

Who sees an approval: its current approvers, the people who decided one of its levels, and
anyone whose `approval:portal:view` reaches the record's company, location and checklist.
Deciding needs `approval:portal:edit` and being one of the current level's approvers; the
submitter never decides their own record (BR-009-01).

A rejection needs a comment. A level that requires a signature needs one drawn and uploaded
first (`POST /approvals/{id}/signature` gives a presigned form for one PNG of at most 200 KB);
the decision names its key, and the file must be there and be a PNG.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from getaudits_shared.blobs import BlobStore
from getaudits_shared.errors import ApiError
from getaudits_shared.filecheck import stored_refusal
from getaudits_shared.ids import new_id
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from getaudits_workflows import engine
from getaudits_workflows.access import (
    APPROVALS,
    DECIDE,
    DECIDE_VIEW,
    Context,
    Scope,
    WorkflowsContext,
    path_id,
)
from getaudits_workflows.internal import Platform

router = APIRouter(tags=["approvals"])

SIGNATURE_MAX = 200 * 1024
PNG = "image/png"
Kind = Literal["audit", "action"]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ApprovalItem(_Camel):
    id: str
    kind: Kind
    record_id: str
    reference: str
    workflow_id: str
    workflow_name: str
    status: str
    level: int
    levels: int
    approver_ids: list[str]
    submitted_by: str | None
    submitted_by_name: str | None
    started_at: datetime
    level_started_at: datetime
    due_at: datetime
    overdue: bool
    you_approve: bool = Field(description="The caller is one of the current level's approvers")


class Counts(_Camel):
    all: int
    audit: int
    action: int


class ApprovalPage(_Camel):
    items: list[ApprovalItem]
    total: int
    counts: Counts


class LevelOut(_Camel):
    """The same fields as a workflow's level; a model of its own so the contract keeps its
    schema name (merging the two would remove a published schema; T5 log)."""

    position: int
    approver_user_ids: list[str]
    approver_role_ids: list[str]
    submitter_manager: bool
    mode: Literal["one", "all"]
    due_hours: int
    require_signature: bool


class StepOut(_Camel):
    id: str
    level: int
    approver_id: str | None
    approver_name: str | None
    decision: Literal["approved", "rejected", "skipped"]
    comment: str | None
    decided_at: datetime
    signature_url: str | None = Field(description="A link to the signature, valid 5 minutes")


class ApprovalOut(ApprovalItem):
    decided_at: datetime | None
    chain: list[LevelOut]
    steps: list[StepOut]
    can_decide: bool


class UploadForm(_Camel):
    """Post the PNG as multipart form data to `url` with these fields, the file last."""

    url: str
    fields: dict[str, str]
    key: str


Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class DecisionIn(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    decision: Literal["approve", "reject"]
    comment: Comment | None = None
    signature_key: Annotated[str, StringConstraints(max_length=512)] | None = None


def _scope(row: dict[str, Any]) -> Scope:
    def one(value: str | None) -> tuple[str, ...]:
        return (value,) if value else ()

    return Scope(
        company_ids=one(row["company_id"]),
        location_ids=one(row["location_id"]),
        checklist_ids=one(row["checklist_id"]),
        department_ids=tuple(row["department_ids"]),
        checklist_tag_ids=tuple(row["checklist_tag_ids"]),
    )


def _approves(ctx: WorkflowsContext, row: dict[str, Any]) -> bool:
    return row["status"] == engine.PENDING and ctx.grant.user_id in row["approver_ids"]


def _sees(ctx: WorkflowsContext, row: dict[str, Any], decided_by_me: bool = False) -> bool:
    if _approves(ctx, row) or decided_by_me:
        return True
    return ctx.can_reach(DECIDE_VIEW, _scope(row), APPROVALS)


def _item(ctx: WorkflowsContext, row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "record_id": row["record_id"],
        "reference": row["reference"],
        "workflow_id": row["workflow_id"],
        "workflow_name": row["workflow_name"],
        "status": row["status"],
        "level": row["current_level"],
        "levels": len(row["chain"]),
        "approver_ids": list(row["approver_ids"]),
        "submitted_by": row["submitted_by"],
        "submitted_by_name": row["submitted_by_name"],
        "started_at": row["started_at"],
        "level_started_at": row["level_started_at"],
        "due_at": row["level_due_at"],
        "overdue": row["status"] == engine.PENDING and row["level_due_at"] <= ctx.now,
        "you_approve": _approves(ctx, row),
    }


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "storage_unavailable", "Signature storage is not set up")
    return store


def _platform(request: Request) -> Platform:
    return request.app.state.platform


@router.get(
    "/approvals",
    response_model=ApprovalPage,
    response_model_by_alias=True,
    summary="Pending approvals the caller may see, with counts per tab (FR-009-05)",
)
async def list_approvals(
    ctx: Context,
    tab: Literal["all", "audit", "action"] = "all",
    approver: Annotated[
        Literal["me", "none", "any"],
        Query(description="me: I approve; none: I do not approve; any: both"),
    ] = "any",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> ApprovalPage:
    ctx.require(DECIDE_VIEW, APPROVALS)
    await ctx.cur.execute(
        "SELECT * FROM workflows.approvals WHERE status = 'pending' ORDER BY level_due_at, id"
    )
    rows = [r for r in await ctx.cur.fetchall() if _sees(ctx, r)]
    if approver == "me":
        rows = [r for r in rows if _approves(ctx, r)]
    elif approver == "none":
        rows = [r for r in rows if not _approves(ctx, r)]
    counts = Counts(
        all=len(rows),
        audit=sum(r["kind"] == "audit" for r in rows),
        action=sum(r["kind"] == "action" for r in rows),
    )
    if tab != "all":
        rows = [r for r in rows if r["kind"] == tab]
    start = (page - 1) * page_size
    return ApprovalPage(
        items=[ApprovalItem(**_item(ctx, r)) for r in rows[start : start + page_size]],
        total=len(rows),
        counts=counts,
    )


async def _steps(ctx: WorkflowsContext, approval_id: str) -> list[dict[str, Any]]:
    await ctx.cur.execute(
        "SELECT * FROM workflows.approval_steps WHERE approval_id = %s"
        " ORDER BY level, decided_at, id",
        (approval_id,),
    )
    return list(await ctx.cur.fetchall())


async def _out(ctx: WorkflowsContext, request: Request, row: dict[str, Any]) -> ApprovalOut:
    steps = await _steps(ctx, row["id"])
    if not _sees(ctx, row, any(s["approver_id"] == ctx.grant.user_id for s in steps)):
        raise ApiError(403, "out_of_scope", "This approval is outside your access")
    store = request.app.state.blobs

    def link(key: str | None) -> str | None:
        if not key or store is None:
            return None
        return store.link(key, "signature.png", PNG)

    return ApprovalOut(
        **_item(ctx, row),
        decided_at=row["decided_at"],
        chain=[LevelOut(position=i, **lvl) for i, lvl in enumerate(row["chain"], start=1)],
        steps=[
            StepOut(
                id=s["id"],
                level=s["level"],
                approver_id=s["approver_id"],
                approver_name=s["approver_name"],
                decision=s["decision"],
                comment=s["comment"],
                decided_at=s["decided_at"],
                signature_url=link(s["signature_key"]),
            )
            for s in steps
        ],
        # Not once the caller approved this level (an "all" level keeps them listed until the
        # others approve; CodeAnt on #404).
        can_decide=_approves(ctx, row)
        and bool(ctx.capsules(DECIDE, APPROVALS))
        and not any(
            s["level"] == row["current_level"]
            and s["approver_id"] == ctx.grant.user_id
            and s["decision"] == "approved"
            for s in steps
        ),
    )


async def _load(ctx: WorkflowsContext, approval_id: str, *, lock: bool = False) -> dict:
    aid = path_id(approval_id, "Approval")
    await ctx.cur.execute(
        sql.SQL("SELECT * FROM workflows.approvals WHERE id = %s")
        + (sql.SQL(" FOR UPDATE") if lock else sql.SQL("")),
        (aid,),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Approval not found")
    return row


@router.get(
    "/approvals/record/{kind}/{record_id}",
    response_model=ApprovalOut,
    response_model_by_alias=True,
    summary="The latest approval of an audit or action, for its approval panel",
)
async def record_approval(
    kind: Kind, record_id: str, ctx: Context, request: Request
) -> ApprovalOut:
    ctx.require(DECIDE_VIEW, APPROVALS)
    rid = path_id(record_id, "Approval")
    await ctx.cur.execute(
        "SELECT * FROM workflows.approvals WHERE kind = %s AND record_id = %s"
        " ORDER BY started_at DESC, id DESC LIMIT 1",
        (kind, rid),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Approval not found")
    return await _out(ctx, request, row)


@router.get(
    "/approvals/{approval_id}",
    response_model=ApprovalOut,
    response_model_by_alias=True,
    summary="One approval with its chain and history",
)
async def get_approval(approval_id: str, ctx: Context, request: Request) -> ApprovalOut:
    ctx.require(DECIDE_VIEW, APPROVALS)
    return await _out(ctx, request, await _load(ctx, approval_id))


def _decider(ctx: WorkflowsContext, row: dict[str, Any]) -> None:
    ctx.require(DECIDE, APPROVALS)
    if row["status"] != engine.PENDING:
        raise ApiError(409, "not_pending", "This approval is already decided")
    if row["submitted_by"] == ctx.grant.user_id:
        raise ApiError(403, "own_submission", "You cannot approve your own submission")
    if ctx.grant.user_id not in row["approver_ids"]:
        raise ApiError(403, "not_approver", "You are not an approver of this level")


def _signature_prefix(ctx: WorkflowsContext, row: dict[str, Any]) -> str:
    return f"{ctx.tenant_id}/signatures/{row['id']}/{row['current_level']}/{ctx.grant.user_id}/"


@router.post(
    "/approvals/{approval_id}/signature",
    response_model=UploadForm,
    response_model_by_alias=True,
    summary="A presigned form to upload the caller's signature for this level (plan A5)",
)
async def signature_upload(approval_id: str, ctx: Context, request: Request) -> UploadForm:
    row = await _load(ctx, approval_id)
    _decider(ctx, row)
    key = _signature_prefix(ctx, row) + new_id()
    form = _store(request).upload_form(key, PNG, SIGNATURE_MAX)
    return UploadForm(url=form["url"], fields=form["fields"], key=key)


async def _decided_by(ctx: WorkflowsContext, row: dict[str, Any]) -> set[str]:
    await ctx.cur.execute(
        "SELECT approver_id FROM workflows.approval_steps"
        " WHERE approval_id = %s AND level = %s AND decision = 'approved'",
        (row["id"], row["current_level"]),
    )
    return {r["approver_id"] for r in await ctx.cur.fetchall()}


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=ApprovalOut,
    response_model_by_alias=True,
    summary="Approve or reject the current level (FR-009-06; AC-009-01 to 03)",
)
async def decide(approval_id: str, body: DecisionIn, ctx: Context, request: Request) -> ApprovalOut:
    row = await _load(ctx, approval_id, lock=True)
    _decider(ctx, row)
    if ctx.grant.user_id in await _decided_by(ctx, row):
        raise ApiError(409, "already_decided", "You already approved this level")
    level = row["chain"][row["current_level"] - 1]
    comment = body.comment or None
    if body.decision == "reject" and not comment:
        raise ApiError(422, "comment_required", "Give a reason for the rejection")
    key = None
    if body.decision == "approve" and level["require_signature"]:
        key = body.signature_key
        if not key:
            raise ApiError(422, "signature_required", "This level needs your signature")
        if not re.fullmatch(re.escape(_signature_prefix(ctx, row)) + "[0-9a-f]{32}", key):
            raise ApiError(422, "signature_invalid", "That signature is not yours for this level")
        head = _store(request).head(key)
        if not head:
            raise ApiError(422, "signature_missing", "Upload the signature first")
        refused = stored_refusal(_store(request), key, PNG)
        if refused:
            _store(request).delete(key)
            if refused.code == "unsafe_file":
                raise ApiError(422, refused.code, refused.message)
            raise ApiError(422, "signature_invalid", "A signature must be a PNG image")
    decision = "approved" if body.decision == "approve" else "rejected"
    await ctx.cur.execute(
        "INSERT INTO workflows.approval_steps (tenant_id, id, approval_id, level, approver_id,"
        " approver_name, decision, comment, signature_key, decided_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            ctx.tenant_id,
            new_id(),
            row["id"],
            row["current_level"],
            ctx.grant.user_id,
            ctx.grant.user_name,
            decision,
            comment,
            key,
            ctx.now,
        ),
    )
    who = {"user_id": ctx.grant.user_id, "user_name": ctx.grant.user_name}
    await engine.write_log(
        ctx.cur,
        ctx.tenant_id,
        "reject" if decision == "rejected" else "decide",
        row["id"],
        {"level": row["current_level"], "decision": decision, "comment": comment},
        request_id=ctx.request_id,
        **who,
    )
    if decision == "rejected":
        await ctx.cur.execute(
            "UPDATE workflows.approvals SET status = 'rejected', decided_at = %s,"
            " updated_at = %s WHERE id = %s",
            (ctx.now, ctx.now, row["id"]),
        )
        row = await _load(ctx, row["id"])
        await engine.decided_event(ctx.cur, row, engine.REJECTED, ctx.now, comment=comment, **who)
    else:
        approved = await _decided_by(ctx, row)
        done = level["mode"] == "one" or set(row["approver_ids"]) <= approved
        if done:
            row = await engine.start_level(
                ctx.cur,
                _platform(request),
                ctx.tenant_id,
                row,
                row["current_level"] + 1,
                ctx.now,
                **who,
            )
    return await _out(ctx, request, await _load(ctx, row["id"]))
