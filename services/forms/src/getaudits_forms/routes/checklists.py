"""Checklist API (003 T7; FR-003-01 to 07, 41, 43; AC-003-01, 07, 13; BR-003-01).

Every request runs in one tenant transaction; access comes from the platform's access grant.
Checklists are archived and restored, never deleted (constitution Article 4).
"""

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Query
from getaudits_shared.activity import write_activity
from getaudits_shared.checklist import move_problems, starter
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page

from getaudits_forms.access import ARCHIVE, CREATE, EDIT, VIEW, Context, FormsContext, path_id
from getaudits_forms.events import checklist_changed
from getaudits_forms.repo import checklists as repo
from getaudits_forms.schemas import (
    MAX_CONTENT_BYTES,
    ChecklistCreateIn,
    ChecklistIn,
    ChecklistOut,
    ChecklistQuery,
    ProblemOut,
)

router = APIRouter(prefix="/checklists", tags=["checklists"])
DUPLICATE = "An active checklist with this name already exists"
COPY_PREFIX = "Copy of "
MAX_NAME = 200


def to_out(row: dict) -> ChecklistOut:
    if row["published_version_id"] is None:
        status = "draft"
    elif row["draft_version_id"] is None:
        status = "published"
    else:
        status = "changes"
    return ChecklistOut.model_validate(
        {
            **row,
            "status": status,
            "archived": row["status"] == repo.ARCHIVED,
            "published_version": row["published_number"],
        }
    )


def _details(row: dict) -> dict[str, Any]:
    """What the activity log records for a checklist's details."""
    keys = ("id", "name", "description", "tag_ids", "department_ids", "status")
    return {k: row[k] for k in keys}


async def _log(ctx: FormsContext, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type="checklist",
        entity_id=after["id"],
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="forms",
    )


async def locked_checklist(ctx: FormsContext, checklist_id: str) -> dict:
    row = await repo.lock_checklist(ctx.cur, checklist_id)
    if row is None:
        raise ApiError(404, "not_found", "Checklist not found")
    return row


async def checklist_out(ctx: FormsContext, checklist_id: str) -> ChecklistOut:
    row = await repo.get_checklist(ctx.cur, checklist_id)
    if row is None:
        raise ApiError(404, "not_found", "Checklist not found")
    return to_out(row)


async def _insert(
    ctx: FormsContext, details: dict[str, Any], content, action: str, extra: dict | None = None
) -> ChecklistOut:
    checklist_id, version_id = new_id(), new_id()
    try:
        await repo.insert_checklist(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            checklist_id=checklist_id,
            version_id=version_id,
            details=details,
            owner_id=ctx.user_id,
            owner_name=ctx.grant.user_name,
            content=content,
        )
    except psycopg.errors.UniqueViolation as exc:  # a concurrent create took the name
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    after = {"id": checklist_id, **details, "status": repo.ACTIVE, **(extra or {})}
    await _log(ctx, action, None, after)
    return await checklist_out(ctx, checklist_id)


@router.get("", response_model=Page[ChecklistOut], response_model_by_alias=True)
async def list_checklists(
    ctx: Context, q: Annotated[ChecklistQuery, Query()]
) -> Page[ChecklistOut]:
    """Active (or archived) checklists the caller may see, filtered, sorted and paged."""
    rows, total = await repo.list_checklists(ctx.cur, q, ctx.scope(VIEW))
    return Page.build([to_out(r) for r in rows], total, q)


@router.post("", status_code=201, response_model=ChecklistOut, response_model_by_alias=True)
async def create_checklist(ctx: Context, body: ChecklistCreateIn) -> ChecklistOut:
    """Start from scratch: a draft with one page and one section (AC-003-01). With
    `origin: "ai"`, the draft is the Copilot draft the person chose to use (010 T5; FR-010-07)."""
    ctx.require_unscoped(CREATE)
    if await repo.name_taken(ctx.cur, body.name):
        raise ApiError(409, "duplicate_name", DUPLICATE)
    details = body.model_dump(exclude={"origin", "content"})
    if body.content is None:
        return await _insert(ctx, details, starter(), "create")
    size = len(body.content.model_dump_json(by_alias=True).encode())
    if size > MAX_CONTENT_BYTES:
        raise ApiError(422, "too_large", "A checklist can hold at most 2 MB", {"bytes": size})
    broken = move_problems(body.content)
    if broken:
        problems = [
            ProblemOut.model_validate(p, from_attributes=True).model_dump(by_alias=True)
            for p in broken
        ]
        raise ApiError(
            422,
            "condition_order",
            "A question can only depend on an earlier question",
            {"problems": problems},
        )
    return await _insert(ctx, {**details, "ai_drafted": True}, body.content, "create_from_ai_draft")


@router.get("/{checklist_id}", response_model=ChecklistOut, response_model_by_alias=True)
async def get_checklist(ctx: Context, checklist_id: str) -> ChecklistOut:
    cid = path_id(checklist_id)
    await ctx.require_checklist(VIEW, cid)
    return await checklist_out(ctx, cid)


@router.put("/{checklist_id}", response_model=ChecklistOut, response_model_by_alias=True)
async def update_checklist(ctx: Context, checklist_id: str, body: ChecklistIn) -> ChecklistOut:
    cid = path_id(checklist_id)
    await ctx.require_checklist(EDIT, cid)
    row = await locked_checklist(ctx, cid)
    if row["status"] == repo.ARCHIVED:
        raise ApiError(409, "archived", "Restore the checklist before editing it")
    if await repo.name_taken(ctx.cur, body.name, except_id=cid):
        raise ApiError(409, "duplicate_name", DUPLICATE)
    details = body.model_dump()
    await repo.update_details(ctx.cur, cid, details, ctx.user_id)
    await _log(ctx, "update", _details(row), {**_details(row), **details})
    await checklist_changed(ctx.cur, cid)
    return await checklist_out(ctx, cid)


@router.post("/{checklist_id}/archive", response_model=ChecklistOut, response_model_by_alias=True)
async def archive_checklist(ctx: Context, checklist_id: str) -> ChecklistOut:
    """Hides it from the active list and from starting audits; versions stay (FR-003-07)."""
    cid = path_id(checklist_id)
    await ctx.require_checklist(ARCHIVE, cid)
    row = await locked_checklist(ctx, cid)
    if row["status"] == repo.ARCHIVED:
        raise ApiError(409, "already_archived", "Checklist is already archived")
    await repo.set_status(ctx.cur, cid, repo.ARCHIVED, ctx.user_id)
    await _log(ctx, "archive", _details(row), {**_details(row), "status": repo.ARCHIVED})
    await checklist_changed(ctx.cur, cid)
    return await checklist_out(ctx, cid)


@router.post("/{checklist_id}/restore", response_model=ChecklistOut, response_model_by_alias=True)
async def restore_checklist(ctx: Context, checklist_id: str) -> ChecklistOut:
    cid = path_id(checklist_id)
    await ctx.require_checklist(ARCHIVE, cid)
    row = await locked_checklist(ctx, cid)
    if row["status"] == repo.ACTIVE:
        raise ApiError(409, "not_archived", "Checklist is not archived")
    if await repo.name_taken(ctx.cur, row["name"], except_id=cid):
        raise ApiError(409, "duplicate_name", "Rename the active checklist with this name first")
    await repo.set_status(ctx.cur, cid, repo.ACTIVE, ctx.user_id)
    await _log(ctx, "restore", _details(row), {**_details(row), "status": repo.ACTIVE})
    await checklist_changed(ctx.cur, cid)
    return await checklist_out(ctx, cid)


def copy_name(name: str, taken: set[str]) -> str:
    """Name a copy: Copy of <name>, then Copy of <name> (2), (3) and so on (200 characters)."""
    base = COPY_PREFIX + name
    for n in range(1, 10_000):
        suffix = "" if n == 1 else f" ({n})"
        candidate = base[: MAX_NAME - len(suffix)].rstrip() + suffix
        if candidate.lower() not in taken:
            return candidate
    raise ApiError(409, "duplicate_name", "Too many copies of this checklist")


@router.post(
    "/{checklist_id}/duplicate",
    status_code=201,
    response_model=ChecklistOut,
    response_model_by_alias=True,
)
async def duplicate_checklist(ctx: Context, checklist_id: str) -> ChecklistOut:
    """A new draft checklist from the source's latest draft or published version (FR-003-05)."""
    cid = path_id(checklist_id)
    await ctx.require_checklist(VIEW, cid)
    ctx.require_unscoped(CREATE)
    source = await locked_checklist(ctx, cid)
    taken = await repo.active_names_like(ctx.cur, (COPY_PREFIX + source["name"])[: MAX_NAME - 8])
    details = {
        "name": copy_name(source["name"], taken),
        "description": source["description"],
        "tag_ids": list(source["tag_ids"]),
        "department_ids": list(source["department_ids"]),
    }
    content = await repo.latest_content(ctx.cur, source)
    return await _insert(ctx, details, content, "duplicate", {"source_id": cid})
