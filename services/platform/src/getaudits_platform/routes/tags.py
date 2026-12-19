"""Tag categories and tags API (feature 002 T13; FR-002-33 to 36; AC-002-17, 18; plan A13).

Tags are tenant-wide. Records carry labels (`<category>: <tag>`); renaming rewrites them in the
same transaction, so the same records keep the tag under its new name.
"""

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Header, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import normalize_id

from getaudits_platform.access import check_company_header, granting, require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import tags as repo
from getaudits_platform.schemas.tags import (
    CategoryIn,
    CategoryOut,
    TagIn,
    TagOut,
    TagRename,
    TagUsage,
    Usage,
)

router = APIRouter(tags=["tags"])
FEATURE = "feat:tags"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]
DUPLICATE = "A tag or category with this name already exists here"
NO_USE = {"locations": 0, "users": 0, "departments": 0}


def _id(value: str, what: str) -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc


def _tag_out(tag: dict, category: str, counts: dict | None = None) -> TagOut:
    lab = repo.label(category, tag["name"])
    return TagOut.model_validate(
        {**tag, "label": lab, "usage": Usage.model_validate((counts or {}).get(lab, NO_USE))}
    )


def _cat_out(cat: dict, tags: list[TagOut] | None = None) -> CategoryOut:
    return CategoryOut.model_validate(
        {**cat, "is_system": cat["name"] == repo.UNCATEGORISED, "tags": tags or []}
    )


async def _log(ctx: RequestContext, entity: str, action: str, before, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type=entity,
        entity_id=after["id"],
        before=_plain(before) if before else None,
        after=_plain(after),
        request_id=ctx.request_id,
    )


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in row.items()}


async def _category(ctx: RequestContext, cid: str, *, lock: bool = False) -> dict:
    row = await repo.get_category(ctx.cur, _id(cid, "Category"), lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Category not found")
    return row


async def _tag(ctx: RequestContext, tid: str, *, lock: bool = False) -> tuple[dict, dict]:
    row = await repo.get_tag(ctx.cur, _id(tid, "Tag"), lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Tag not found")
    return row, await repo.get_category(ctx.cur, row["category_id"])


def _not_system(cat: dict) -> None:
    if cat["name"] == repo.UNCATEGORISED:
        raise ApiError(403, "system_record", "The Uncategorised category cannot be changed")


@router.get("/tag-categories", response_model=list[CategoryOut], summary="List the tag catalogue")
async def list_categories(
    request: Request,
    claims: ClaimsDep,
    x_company_id: CompanyHeader = None,
    include_archived: bool = False,
) -> list[CategoryOut]:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "tag:portal:view")
        cats = await repo.categories(ctx.cur, include_archived=include_archived)
        tags = await repo.tags(ctx.cur, include_archived=include_archived)
        counts = await repo.usage_counts(ctx.cur)
    names = {c["id"]: c["name"] for c in cats}
    grouped: dict[str, list[TagOut]] = {c["id"]: [] for c in cats}
    for tag in tags:
        if tag["category_id"] in grouped:
            grouped[tag["category_id"]].append(_tag_out(tag, names[tag["category_id"]], counts))
    return [_cat_out(c, grouped[c["id"]]) for c in cats]


@router.post(
    "/tag-categories", response_model=CategoryOut, status_code=201, summary="Add a tag category"
)
async def create_category(
    request: Request, claims: ClaimsDep, body: CategoryIn, x_company_id: CompanyHeader = None
) -> CategoryOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "tag:portal:create")
            row = await repo.insert_category(ctx.cur, ctx.tenant_id, body.name)
            await _log(ctx, "tag_category", "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    return _cat_out(row)


@router.put(
    "/tag-categories/{category_id}", response_model=CategoryOut, summary="Rename a tag category"
)
async def rename_category(
    request: Request,
    claims: ClaimsDep,
    category_id: str,
    body: CategoryIn,
    x_company_id: CompanyHeader = None,
) -> CategoryOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "tag:portal:edit")
            before = await _category(ctx, category_id, lock=True)
            _not_system(before)
            after = await repo.update_category(ctx.cur, before["id"], {"name": body.name})
            for tag in await repo.category_tags(ctx.cur, before["id"]):
                await repo.rewrite_label(
                    ctx.cur,
                    repo.label(before["name"], tag["name"]),
                    repo.label(after["name"], tag["name"]),
                )
            await _log(ctx, "tag_category", "update", before, after)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    return _cat_out(after)


async def _set_category_status(request, claims, category_id, x_company_id, status: int):
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "tag:portal:archive")
        before = await _category(ctx, category_id, lock=True)
        _not_system(before)
        if before["status"] == status:
            return _cat_out(before)
        after = await repo.update_category(ctx.cur, before["id"], {"status": status})
        await _log(ctx, "tag_category", action, before, after)
    return _cat_out(after)


@router.post(
    "/tag-categories/{category_id}/archive",
    response_model=CategoryOut,
    summary="Archive a tag category",
)
async def archive_category(
    request: Request, claims: ClaimsDep, category_id: str, x_company_id: CompanyHeader = None
) -> CategoryOut:
    return await _set_category_status(request, claims, category_id, x_company_id, 2)


@router.post(
    "/tag-categories/{category_id}/restore",
    response_model=CategoryOut,
    summary="Restore a tag category",
)
async def restore_category(
    request: Request, claims: ClaimsDep, category_id: str, x_company_id: CompanyHeader = None
) -> CategoryOut:
    return await _set_category_status(request, claims, category_id, x_company_id, 1)


@router.post("/tags", response_model=TagOut, status_code=201, summary="Add a tag")
async def create_tag(
    request: Request, claims: ClaimsDep, body: TagIn, x_company_id: CompanyHeader = None
) -> TagOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "tag:portal:create")
            cat = await repo.get_category(ctx.cur, _id(body.category_id, "Category"))
            if cat is None or cat["status"] != 1:
                raise ApiError(422, "invalid_category", "Choose an active category")
            row = await repo.insert_tag(ctx.cur, ctx.tenant_id, cat["id"], body.name)
            await _log(ctx, "tag", "create", None, row)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    return _tag_out(row, cat["name"])


@router.put("/tags/{tag_id}", response_model=TagOut, summary="Rename a tag")
async def rename_tag(
    request: Request,
    claims: ClaimsDep,
    tag_id: str,
    body: TagRename,
    x_company_id: CompanyHeader = None,
) -> TagOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "tag:portal:edit")
            before, cat = await _tag(ctx, tag_id, lock=True)
            after = await repo.update_tag(ctx.cur, before["id"], {"name": body.name})
            await repo.rewrite_label(
                ctx.cur, repo.label(cat["name"], before["name"]), repo.label(cat["name"], body.name)
            )
            await _log(ctx, "tag", "update", before, after)
            counts = await repo.usage_counts(ctx.cur)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE) from exc
    return _tag_out(after, cat["name"], counts)


async def _set_tag_status(request, claims, tag_id, x_company_id, status: int) -> TagOut:
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "tag:portal:archive")
        before, cat = await _tag(ctx, tag_id, lock=True)
        after = before
        if before["status"] != status:
            after = await repo.update_tag(ctx.cur, before["id"], {"status": status})
            await _log(ctx, "tag", action, before, after)
        counts = await repo.usage_counts(ctx.cur)
    return _tag_out(after, cat["name"], counts)


@router.post("/tags/{tag_id}/archive", response_model=TagOut, summary="Archive a tag")
async def archive_tag(
    request: Request, claims: ClaimsDep, tag_id: str, x_company_id: CompanyHeader = None
) -> TagOut:
    """Records that carry the tag keep it; it can no longer be applied (AC-002-17)."""
    return await _set_tag_status(request, claims, tag_id, x_company_id, 2)


@router.post("/tags/{tag_id}/restore", response_model=TagOut, summary="Restore a tag")
async def restore_tag(
    request: Request, claims: ClaimsDep, tag_id: str, x_company_id: CompanyHeader = None
) -> TagOut:
    return await _set_tag_status(request, claims, tag_id, x_company_id, 1)


@router.get("/tags/{tag_id}/usage", response_model=TagUsage, summary="Where a tag is applied")
async def tag_usage(
    request: Request, claims: ClaimsDep, tag_id: str, x_company_id: CompanyHeader = None
) -> TagUsage:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "tag:portal:view")
        tag, cat = await _tag(ctx, tag_id)
        found = await repo.usage(ctx.cur, repo.label(cat["name"], tag["name"]))
    return TagUsage.model_validate(found)


# Anyone who may tag a record, or manage tags, may list the labels they can apply.
TAGGERS = (
    (FEATURE, "tag:portal:view"),
    ("feat:locations", "location:portal:create"),
    ("feat:locations", "location:portal:edit"),
    ("feat:users", "user:portal:create"),
    ("feat:users", "user:portal:edit"),
    ("feat:policies", "policy:portal:create"),
    ("feat:policies", "policy:portal:edit"),
)


@router.get("/tag-labels", response_model=list[str], summary="Labels that can be applied")
async def tag_labels(
    request: Request, claims: ClaimsDep, x_company_id: CompanyHeader = None
) -> list[str]:
    """Active tags of active categories, as the labels records carry (FR-002-35)."""
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        if not any(granting(ctx.access, f, a) for f, a in TAGGERS):
            raise ApiError(403, "forbidden", "Not allowed: tag labels")
        return await repo.active_labels(ctx.cur)
