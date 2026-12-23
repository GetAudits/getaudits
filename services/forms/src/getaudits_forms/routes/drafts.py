"""Draft, publish and version API (003 T8; FR-003-22, 30 to 34; AC-003-02 to 06).

A checklist has at most one draft. Saves carry the revision they started from; an older one is
refused (plan A8). Publish stores the draft as the next version number, which never changes
again (plan A7; the database trigger enforces it).
"""

from fastapi import APIRouter, BackgroundTasks, Path, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.checklist import (
    Content,
    Problem,
    move_problems,
    validate_for_publish,
    without_disabled,
)
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id

from getaudits_forms.access import ARCHIVE, EDIT, VIEW, Context, FormsContext, path_id
from getaudits_forms.events import checklist_changed
from getaudits_forms.platform import mark_get_started_done
from getaudits_forms.repo import checklists as repo
from getaudits_forms.routes.checklists import checklist_out, locked_checklist
from getaudits_forms.schemas import (
    MAX_CONTENT_BYTES,
    ChecklistOut,
    DraftIn,
    DraftOut,
    ProblemOut,
    ProblemsOut,
    PublishIn,
    RevisionIn,
    VersionContentOut,
    VersionOut,
)

router = APIRouter(prefix="/checklists/{checklist_id}", tags=["drafts"])
STALE = "Someone else saved this draft. Reload to see their changes."
Number = Path(ge=1, le=1_000_000)


def _problems(problems: list[Problem]) -> list[dict]:
    return [
        ProblemOut.model_validate(p, from_attributes=True).model_dump(by_alias=True)
        for p in problems
    ]


async def _log(ctx: FormsContext, cid: str, action: str, before: dict | None, after: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        action=action,
        entity_type="checklist",
        entity_id=cid,
        before=before,
        after=after,
        request_id=ctx.request_id,
        schema="forms",
    )


async def _editable(ctx: FormsContext, checklist_id: str, action: str = EDIT) -> tuple[str, dict]:
    cid = path_id(checklist_id)
    await ctx.require_checklist(action, cid)
    row = await locked_checklist(ctx, cid)
    if row["status"] == repo.ARCHIVED:
        raise ApiError(409, "archived", "Restore the checklist before changing it")
    return cid, row


async def _draft_out(ctx: FormsContext, cid: str, row: dict) -> DraftOut:
    has_draft = row["draft_version_id"] is not None
    version = await repo.get_version(
        ctx.cur, row["draft_version_id"] if has_draft else row["published_version_id"]
    )
    return DraftOut(
        checklist_id=cid,
        version_id=version["id"] if has_draft else None,
        has_draft=has_draft,
        revision=version["revision"] if has_draft else 0,
        content=version["content"],
        updated_at=version["updated_at"],
    )


async def _replace_draft(
    ctx: FormsContext, cid: str, row: dict, revision: int, content: Content
) -> tuple[int, int]:
    """Write `content` as the draft if `revision` is current. Returns (before, after) revisions."""
    if row["draft_version_id"] is None:
        if revision != 0:
            raise ApiError(409, "stale_draft", STALE)
        version_id = new_id()
        await repo.insert_draft(ctx.cur, ctx.tenant_id, cid, version_id, content)
        await repo.set_versions(
            ctx.cur,
            cid,
            ctx.user_id,
            draft_version_id=version_id,
            published_version_id=row["published_version_id"],
            in_use=row["in_use"],
        )
        return 0, 1
    current = (await repo.get_version(ctx.cur, row["draft_version_id"]))["revision"]
    if revision != current:
        raise ApiError(409, "stale_draft", STALE)
    await repo.save_draft(ctx.cur, row["draft_version_id"], content)
    return current, current + 1


@router.get("/draft", response_model=DraftOut, response_model_by_alias=True)
async def get_draft(ctx: Context, checklist_id: str) -> DraftOut:
    cid = path_id(checklist_id)
    await ctx.require_checklist(VIEW, cid)
    row = await locked_checklist(ctx, cid)
    return await _draft_out(ctx, cid, row)


@router.put("/draft", response_model=DraftOut, response_model_by_alias=True)
async def save_draft(ctx: Context, checklist_id: str, body: DraftIn) -> DraftOut:
    """Autosave target (FR-003-22). Refuses an out-of-date revision and broken condition order."""
    cid, row = await _editable(ctx, checklist_id)
    size = len(body.content.model_dump_json(by_alias=True).encode())
    if size > MAX_CONTENT_BYTES:
        raise ApiError(422, "too_large", "A checklist can hold at most 2 MB", {"bytes": size})
    broken = move_problems(body.content)
    if broken:
        raise ApiError(
            422,
            "condition_order",
            "A question can only depend on an earlier question",
            {"problems": _problems(broken)},
        )
    before, after = await _replace_draft(ctx, cid, row, body.revision, body.content)
    await repo.clear_ai_drafted(ctx.cur, cid)
    await _log(ctx, cid, "update_draft", {"revision": before}, {"revision": after})
    row = await repo.lock_checklist(ctx.cur, cid)
    return await _draft_out(ctx, cid, row)


@router.post("/draft/validate", response_model=ProblemsOut, response_model_by_alias=True)
async def validate_draft(ctx: Context, checklist_id: str) -> ProblemsOut:
    """What would stop a publish, each with its page, section and question."""
    cid = path_id(checklist_id)
    await ctx.require_checklist(VIEW, cid)
    row = await locked_checklist(ctx, cid)
    content = await repo.latest_content(ctx.cur, row)
    return ProblemsOut.model_validate({"problems": _problems(validate_for_publish(content))})


@router.post("/publish", response_model=ChecklistOut, response_model_by_alias=True)
async def publish(
    ctx: Context,
    checklist_id: str,
    body: PublishIn,
    request: Request,
    background: BackgroundTasks,
) -> ChecklistOut:
    """Draft to the next version (FR-003-30); with no draft, puts an unpublished one back in use."""
    out, first = await publish_checklist(ctx, checklist_id, body)
    if first:
        # 008 T4 (plan A7): the tenant's first publish marks get started done, after the commit.
        background.add_task(mark_get_started_done, request, ctx.tenant_id, ctx.user_id)
    return out


async def publish_checklist(
    ctx: FormsContext, checklist_id: str, body: PublishIn
) -> tuple[ChecklistOut, bool]:
    """Publish; the flag says whether this was the tenant's first published checklist."""
    cid, row = await _editable(ctx, checklist_id)
    if row["draft_version_id"] is None:
        if row["published_version_id"] is None or row["in_use"]:
            raise ApiError(409, "no_draft", "There is no draft to publish")
        await repo.set_versions(
            ctx.cur,
            cid,
            ctx.user_id,
            draft_version_id=None,
            published_version_id=row["published_version_id"],
            in_use=True,
        )
        version = await repo.get_version(ctx.cur, row["published_version_id"])
        await _log(ctx, cid, "publish", {"in_use": False}, {"number": version["number"]})
        await checklist_changed(ctx.cur, cid)
        return await checklist_out(ctx, cid), False
    draft = await repo.get_version(ctx.cur, row["draft_version_id"])
    if body.revision is not None and body.revision != draft["revision"]:
        raise ApiError(409, "stale_draft", STALE)
    content = Content.model_validate(draft["content"])
    problems = validate_for_publish(content)
    if problems:
        raise ApiError(
            422,
            "invalid_content",
            "Fix these before publishing",
            {"problems": _problems(problems)},
        )
    await ctx.cur.execute(
        "SELECT EXISTS (SELECT 1 FROM forms.checklists"
        " WHERE published_version_id IS NOT NULL AND id <> %s) AS any",
        (cid,),
    )
    first = not (await ctx.cur.fetchone())["any"] and row["published_version_id"] is None
    number = await repo.next_number(ctx.cur, cid)
    # 019 plan A2: the version leaves out disabled questions; the draft keeps them.
    published = without_disabled(content)
    kept_draft = None
    if published != content:
        await repo.save_draft(ctx.cur, draft["id"], published)
        kept_draft = new_id()
        await repo.insert_draft(ctx.cur, ctx.tenant_id, cid, kept_draft, content)
    await repo.publish_version(ctx.cur, draft["id"], number, ctx.user_id, ctx.grant.user_name)
    await repo.clear_ai_drafted(ctx.cur, cid)
    await repo.set_versions(
        ctx.cur,
        cid,
        ctx.user_id,
        draft_version_id=kept_draft,
        published_version_id=draft["id"],
        in_use=True,
    )
    before = {"published_version_id": row["published_version_id"]}
    await _log(ctx, cid, "publish", before, {"number": number, "version_id": draft["id"]})
    await checklist_changed(ctx.cur, cid)
    return await checklist_out(ctx, cid), first


@router.post("/unpublish", response_model=ChecklistOut, response_model_by_alias=True)
async def unpublish(ctx: Context, checklist_id: str) -> ChecklistOut:
    """Out of use for new audits, not archived (FR-003-33)."""
    cid, row = await _editable(ctx, checklist_id, ARCHIVE)
    if row["published_version_id"] is None or not row["in_use"]:
        raise ApiError(409, "not_published", "The checklist is not in use")
    await repo.set_versions(
        ctx.cur,
        cid,
        ctx.user_id,
        draft_version_id=row["draft_version_id"],
        published_version_id=row["published_version_id"],
        in_use=False,
    )
    await _log(ctx, cid, "unpublish", {"in_use": True}, {"in_use": False})
    await checklist_changed(ctx.cur, cid)
    return await checklist_out(ctx, cid)


@router.post("/discard-draft", response_model=ChecklistOut, response_model_by_alias=True)
async def discard_draft(ctx: Context, checklist_id: str) -> ChecklistOut:
    """Back to the published version (FR-003-32). The draft row stays, no longer current."""
    cid, row = await _editable(ctx, checklist_id)
    if row["published_version_id"] is None:
        raise ApiError(409, "never_published", "Archive a checklist that was never published")
    if row["draft_version_id"] is None:
        raise ApiError(409, "no_draft", "There is no draft to discard")
    await repo.set_versions(
        ctx.cur,
        cid,
        ctx.user_id,
        draft_version_id=None,
        published_version_id=row["published_version_id"],
        in_use=row["in_use"],
    )
    await _log(
        ctx, cid, "discard_draft", {"draft_version_id": row["draft_version_id"]}, {"id": cid}
    )
    return await checklist_out(ctx, cid)


def _version_out(v: dict) -> VersionOut:
    return VersionOut.model_validate(v)


@router.get("/versions", response_model=list[VersionOut], response_model_by_alias=True)
async def list_versions(ctx: Context, checklist_id: str) -> list[VersionOut]:
    """Published versions, newest first (FR-003-34)."""
    cid = path_id(checklist_id)
    await ctx.require_checklist(VIEW, cid)
    await locked_checklist(ctx, cid)
    return [_version_out(v) for v in await repo.published_versions(ctx.cur, cid)]


async def _version(ctx: FormsContext, cid: str, number: int) -> dict:
    version = await repo.version_by_number(ctx.cur, cid, number)
    if version is None:
        raise ApiError(404, "not_found", "Version not found")
    return version


@router.get("/versions/{number}", response_model=VersionContentOut, response_model_by_alias=True)
async def get_version(ctx: Context, checklist_id: str, number: int = Number) -> VersionContentOut:
    cid = path_id(checklist_id)
    await ctx.require_checklist(VIEW, cid)
    await locked_checklist(ctx, cid)
    return VersionContentOut.model_validate(await _version(ctx, cid, number))


@router.post("/versions/{number}/to-draft", response_model=DraftOut, response_model_by_alias=True)
async def version_to_draft(
    ctx: Context, checklist_id: str, body: RevisionIn, number: int = Number
) -> DraftOut:
    """Replace the draft with an older version's content (the screen asks first)."""
    cid, row = await _editable(ctx, checklist_id)
    version = await _version(ctx, cid, number)
    content = Content.model_validate(version["content"])
    before, after = await _replace_draft(ctx, cid, row, body.revision, content)
    await _log(ctx, cid, "to_draft", {"revision": before}, {"revision": after, "number": number})
    row = await repo.lock_checklist(ctx.cur, cid)
    return await _draft_out(ctx, cid, row)
