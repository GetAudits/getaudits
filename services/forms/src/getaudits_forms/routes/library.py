"""Bulk actions, field types, favourites and reads for other modules (003 T9; FR-003-04, 12,
15, 20, 35; AC-003-09, 11)."""

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Query, Request
from getaudits_shared.access_grant import grants_action
from getaudits_shared.activity import write_activity
from getaudits_shared.checklist import Question
from getaudits_shared.errors import ApiError
from getaudits_shared.field_types import COLOURS, FIELD_TYPES, PRESETS
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page
from pydantic import TypeAdapter, ValidationError

from getaudits_forms.access import (
    ARCHIVE,
    CREATE,
    EDIT,
    FEATURE,
    VIEW,
    Context,
    FormsContext,
    path_id,
)
from getaudits_forms.events import checklist_changed
from getaudits_forms.platform import mark_get_started_done
from getaudits_forms.repo import checklists as checklists_repo
from getaudits_forms.repo import library as repo
from getaudits_forms.routes.checklists import archive_checklist, locked_checklist
from getaudits_forms.routes.drafts import publish_checklist, unpublish
from getaudits_forms.schemas import (
    BulkIn,
    BulkOut,
    BulkResult,
    FavouriteIn,
    FavouriteOut,
    FavouriteRename,
    FieldTypeOut,
    FieldTypesOut,
    ModuleVersionOut,
    PublishedOut,
    PublishedQuery,
    PublishIn,
)

router = APIRouter(tags=["library"])
QUESTION = TypeAdapter(Question)
PLACEHOLDER_ID = "0" * 32
NOT_STORED = {"id", "condition"}  # a favourite is a field, not its place in a checklist


async def _log(ctx: FormsContext, entity: str, entity_id: str, action: str, before, after) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type=entity,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="forms",
    )


# Bulk (FR-003-04)

BULK_ACTION = {"archive": ARCHIVE, "unpublish": ARCHIVE, "publish": EDIT, "assign_department": EDIT}


async def _assign_department(ctx: FormsContext, checklist_id: str, department_id: str) -> None:
    cid = path_id(checklist_id)
    await ctx.require_checklist(EDIT, cid)
    row = await locked_checklist(ctx, cid)
    if row["status"] == checklists_repo.ARCHIVED:
        raise ApiError(409, "archived", "Restore the checklist before changing it")
    if department_id in row["department_ids"]:
        return
    await repo.add_department(ctx.cur, cid, department_id, ctx.user_id)
    before = {"department_ids": list(row["department_ids"])}
    after = {"department_ids": [*row["department_ids"], department_id]}
    await _log(ctx, "checklist", cid, "update", before, after)
    await checklist_changed(ctx.cur, cid)


async def _one(ctx: FormsContext, body: BulkIn, checklist_id: str) -> bool:
    """True when this was the tenant's first published checklist (008 plan A7)."""
    if body.action == "archive":
        await archive_checklist(ctx, checklist_id)
    elif body.action == "unpublish":
        await unpublish(ctx, checklist_id)
    elif body.action == "publish":
        return (await publish_checklist(ctx, checklist_id, PublishIn()))[1]
    else:
        await _assign_department(ctx, checklist_id, body.department_id or "")
    return False


@router.post(
    "/checklists/bulk", response_model=BulkOut, response_model_by_alias=True, tags=["checklists"]
)
async def bulk(
    ctx: Context, body: BulkIn, request: Request, background: BackgroundTasks
) -> BulkOut:
    """Each checklist in its own savepoint: one refusal never undoes another's success."""
    ctx.require(BULK_ACTION[body.action])
    results = []
    first = False
    for checklist_id in body.ids:
        try:
            async with ctx.cur.connection.transaction():
                first = await _one(ctx, body, checklist_id) or first
        except ApiError as err:
            results.append(
                BulkResult(id=checklist_id, ok=False, code=err.code, message=err.message)
            )
        else:
            results.append(BulkResult(id=checklist_id, ok=True))
    if first:
        background.add_task(mark_get_started_done, request, ctx.tenant_id, ctx.user_id)
    return BulkOut(results=results)


# Field types (FR-003-12, 15)


def _defaults(code: str) -> dict[str, Any]:
    question = QUESTION.validate_python({"id": PLACEHOLDER_ID, "type": code})
    return question.model_dump(mode="json", by_alias=True, exclude=NOT_STORED)


FIELD_TYPES_OUT = FieldTypesOut(
    types=[FieldTypeOut(**t.model_dump(), defaults=_defaults(t.code)) for t in FIELD_TYPES],
    presets=[p.model_dump(mode="json", by_alias=True) for p in PRESETS],
    colours=list(COLOURS),
)


@router.get("/field-types", response_model=FieldTypesOut, response_model_by_alias=True)
async def field_types(ctx: Context) -> FieldTypesOut:
    ctx.require(VIEW)
    return FIELD_TYPES_OUT


# Favourites (FR-003-20, AC-003-09)


def _require_author(ctx: FormsContext) -> None:
    """Saving fields for later is part of building checklists: create or edit."""
    if not any(grants_action(ctx.grant, FEATURE, a) for a in (CREATE, EDIT)):
        raise ApiError(403, "forbidden", "Not allowed: build checklists")


def _settings(field_type: str, settings: dict[str, Any]) -> dict[str, Any]:
    given = settings.get("type", field_type)
    if given != field_type:
        raise ApiError(422, "type_mismatch", "The settings are for another field type")
    try:
        question = QUESTION.validate_python(
            {**settings, "id": PLACEHOLDER_ID, "type": field_type, "condition": None}
        )
    except ValidationError as exc:
        details = exc.errors(include_url=False, include_context=False, include_input=False)
        raise ApiError(
            422, "invalid_settings", "These field settings are not valid", details
        ) from exc
    return question.model_dump(mode="json", by_alias=True, exclude=NOT_STORED)


async def _own(ctx: FormsContext, favourite_id: str) -> dict:
    row = await repo.own_favourite(ctx.cur, path_id(favourite_id, "Favourite"), ctx.user_id)
    if row is None:
        raise ApiError(404, "not_found", "Favourite not found")
    return row


@router.get("/favourites", response_model=list[FavouriteOut], response_model_by_alias=True)
async def list_favourites(ctx: Context) -> list[FavouriteOut]:
    _require_author(ctx)
    return [FavouriteOut.model_validate(r) for r in await repo.favourites(ctx.cur, ctx.user_id)]


@router.post(
    "/favourites", status_code=201, response_model=FavouriteOut, response_model_by_alias=True
)
async def create_favourite(ctx: Context, body: FavouriteIn) -> FavouriteOut:
    _require_author(ctx)
    settings = _settings(body.field_type, body.settings)
    if await repo.favourite_count(ctx.cur, ctx.user_id) >= repo.MAX_FAVOURITES:
        raise ApiError(409, "too_many", f"Keep at most {repo.MAX_FAVOURITES} favourites")
    fid = new_id()
    await repo.insert_favourite(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        favourite_id=fid,
        user_id=ctx.user_id,
        name=body.name,
        field_type=body.field_type,
        settings=settings,
    )
    await _log(ctx, "favourite", fid, "create", None, {"name": body.name, "type": body.field_type})
    return FavouriteOut.model_validate(await repo.own_favourite(ctx.cur, fid, ctx.user_id))


@router.put("/favourites/{favourite_id}", response_model=FavouriteOut, response_model_by_alias=True)
async def rename_favourite(ctx: Context, favourite_id: str, body: FavouriteRename) -> FavouriteOut:
    _require_author(ctx)
    row = await _own(ctx, favourite_id)
    await repo.rename_favourite(ctx.cur, row["id"], body.name)
    await _log(ctx, "favourite", row["id"], "update", {"name": row["name"]}, {"name": body.name})
    return FavouriteOut.model_validate(await repo.own_favourite(ctx.cur, row["id"], ctx.user_id))


@router.post(
    "/favourites/{favourite_id}/archive",
    response_model=FavouriteOut,
    response_model_by_alias=True,
)
async def archive_favourite(ctx: Context, favourite_id: str) -> FavouriteOut:
    """Removed from the palette; kept, not deleted (plan A12)."""
    _require_author(ctx)
    row = await _own(ctx, favourite_id)
    await repo.archive_favourite(ctx.cur, row["id"])
    await _log(ctx, "favourite", row["id"], "archive", {"status": 1}, {"status": 2})
    return FavouriteOut.model_validate(row)


# Reads for other modules (FR-003-35, plan A13)


@router.get("/published", response_model=Page[PublishedOut], response_model_by_alias=True)
async def published(ctx: Context, q: Annotated[PublishedQuery, Query()]) -> Page[PublishedOut]:
    """Checklists other modules may use now: active, in use, in the caller's scope."""
    rows, total = await repo.published(ctx.cur, q, ctx.scope(VIEW))
    return Page.build([PublishedOut.model_validate(r) for r in rows], total, q)


@router.get("/versions/{version_id}", response_model=ModuleVersionOut, response_model_by_alias=True)
async def module_version(ctx: Context, version_id: str) -> ModuleVersionOut:
    """One published version's content, for schedules, audits and reports."""
    vid = path_id(version_id, "Version")
    scope = ctx.scope(VIEW)
    row = await repo.published_version(ctx.cur, vid)
    if row is None:
        raise ApiError(404, "not_found", "Version not found")
    if scope is not None and not scope.covers(
        row["checklist_id"], row["department_ids"], row["tag_ids"]
    ):
        raise ApiError(403, "out_of_scope", "Checklist is outside your access")
    return ModuleVersionOut.model_validate(row)
