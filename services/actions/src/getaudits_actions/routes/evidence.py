"""Evidence on actions: notes, photos and PDF files (006 T8; FR-006-09, 14; plan A11).

The 005 attachment pattern: the browser asks for an upload form, sends the file straight to
the store, then asks the service to complete it; the service keeps the file only if its first
bytes show the declared type. A note is kept at once. Evidence changes only while the action
is being worked (open, in progress or rejected), by someone who may work it; anyone who can
see the action, and its reviewers, read it. Removal hides the file and tags it for the store's
lifecycle rule; the record stays.
"""

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from getaudits_shared.blobs import MAX_SIZE, BlobStore, allowed
from getaudits_shared.errors import ApiError, error_body
from getaudits_shared.filecheck import stored_refusal
from getaudits_shared.ids import new_id
from psycopg import sql

from getaudits_actions import media
from getaudits_actions.access import REVIEW, VIEW, ActionsContext, Context, path_id
from getaudits_actions.routes.actions import load
from getaudits_actions.routes.common import log
from getaudits_actions.routes.lifecycle import WORKABLE, covered, for_work, in_status, locked
from getaudits_actions.schemas import (
    EvidenceCreated,
    EvidenceIn,
    EvidenceOut,
    LinkOut,
    UploadForm,
)

router = APIRouter(tags=["evidence"])

PER_ACTION = 50
COLUMNS = sql.SQL(
    "id, action_id, kind, note, file_name, content_type, size, storage_key, state,"
    " added_by, added_by_name, added_at"
)
SELECT_ONE = sql.SQL("SELECT {c} FROM actions.evidence WHERE id = %s").format(c=COLUMNS)
MARK_REMOVED = sql.SQL(
    "UPDATE actions.evidence SET state = 'removed', removed_by = %s, removed_at = %s"
    " WHERE id = %s RETURNING {c}"
).format(c=COLUMNS)
STORED = sql.SQL("UPDATE actions.evidence SET state = 'stored' WHERE id = %s RETURNING {c}").format(
    c=COLUMNS
)
LISTED = sql.SQL(
    "SELECT {c} FROM actions.evidence WHERE action_id = %s AND state <> 'removed'"
    " ORDER BY added_at, id"
).format(c=COLUMNS)
INSERT = sql.SQL(
    "INSERT INTO actions.evidence (id, tenant_id, action_id, kind, note, file_name,"
    " content_type, size, storage_key, state, added_by, added_by_email, added_by_name, added_at)"
    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {c}"
).format(c=COLUMNS)


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "files_unavailable", "File storage is not configured")
    return store


def evidence_out(row: dict[str, Any]) -> EvidenceOut:
    return EvidenceOut.model_validate(row)


def _details(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "evidenceId": row["id"],
        "kind": row["kind"],
        "fileName": row["file_name"],
        "note": row["note"],
    }


async def _touch(ctx: ActionsContext, action_id: str) -> None:
    await ctx.cur.execute(
        "UPDATE actions.actions SET updated_at = %s, revision = revision + 1 WHERE id = %s",
        (ctx.now, action_id),
    )


async def evidence_row(ctx: ActionsContext, evidence_id: str) -> dict[str, Any]:
    await ctx.cur.execute(SELECT_ONE, (path_id(evidence_id, "Evidence"),))
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Evidence not found")
    return row


@router.get(
    "/actions/{action_id}/evidence",
    response_model=list[EvidenceOut],
    response_model_by_alias=True,
    summary="The action's evidence, oldest first (removed items left out)",
)
async def list_evidence(ctx: Context, action_id: str) -> list[EvidenceOut]:
    return await listed(ctx, await load(ctx, action_id, VIEW))


async def listed(ctx: ActionsContext, action: dict[str, Any]) -> list[EvidenceOut]:
    await ctx.cur.execute(LISTED, (action["id"],))
    return [evidence_out(r) for r in await ctx.cur.fetchall()]


@router.post(
    "/actions/{action_id}/evidence",
    status_code=201,
    response_model=EvidenceCreated,
    response_model_by_alias=True,
    summary="Add a note, or a photo or PDF file: returns the upload form (FR-006-09)",
)
async def add_evidence(
    ctx: Context, action_id: str, body: EvidenceIn, request: Request
) -> EvidenceCreated:
    return await add_to(ctx, await for_work(ctx, action_id), body, request)


async def add_to(
    ctx: ActionsContext, action: dict[str, Any], body: EvidenceIn, request: Request
) -> EvidenceCreated:
    """Add evidence to an action the caller may work (staff or a third party)."""
    in_status(action, *WORKABLE)
    store = None
    if body.kind != "note":
        if not allowed(body.kind, body.content_type or ""):
            raise ApiError(
                422,
                "unsupported_file",
                "Photos must be JPEG, PNG, WebP or HEIC and files PDF",
                {"kind": body.kind, "contentType": body.content_type},
            )
        store = _store(request)
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM actions.evidence WHERE action_id = %s AND state <> 'removed'",
        (action["id"],),
    )
    if (await ctx.cur.fetchone())["n"] >= PER_ACTION:
        raise ApiError(422, "too_much_evidence", f"At most {PER_ACTION} items of evidence")
    evidence_id = new_id()
    key = None if store is None else f"{ctx.tenant_id}/{action['id']}/{evidence_id}"
    await ctx.cur.execute(
        INSERT,
        (
            evidence_id,
            ctx.tenant_id,
            action["id"],
            body.kind,
            body.note if body.kind == "note" else None,
            body.file_name,
            body.content_type,
            body.size,
            key,
            "stored" if store is None else "pending",
            ctx.user_id,
            getattr(ctx, "email", None),
            ctx.user_name,
            ctx.now,
        ),
    )
    row = await ctx.cur.fetchone()
    if store is None:
        await _touch(ctx, action["id"])
        await log(ctx, "evidence_add", "action", action["id"], _details(row))
        return EvidenceCreated(evidence=evidence_out(row), upload=None)
    form = store.upload_form(key, body.content_type, MAX_SIZE)
    return EvidenceCreated(evidence=evidence_out(row), upload=UploadForm(**form))


@router.post(
    "/evidence/{evidence_id}/complete",
    response_model=EvidenceOut,
    response_model_by_alias=True,
    responses={422: {"description": "The file is not the type it claimed; it was removed"}},
    summary="Check an uploaded file by its content and keep it",
)
async def complete_evidence(
    ctx: Context, evidence_id: str, request: Request
) -> EvidenceOut | JSONResponse:
    row = await evidence_row(ctx, evidence_id)
    return await complete_on(ctx, row, await for_work(ctx, row["action_id"]), request)


async def complete_on(
    ctx: ActionsContext, row: dict[str, Any], action: dict[str, Any], request: Request
) -> EvidenceOut | JSONResponse:
    if row["state"] == "stored":
        return evidence_out(row)
    if row["state"] == "removed":
        raise ApiError(409, "removed", "The evidence was removed")
    in_status(action, *WORKABLE)
    store = _store(request)
    head = store.head(row["storage_key"])
    if not head:
        raise ApiError(409, "upload_missing", "The file has not been uploaded yet")
    refused = stored_refusal(store, row["storage_key"], row["content_type"])
    if refused:
        # Keep the refusal: mark the record removed and drop the file, then answer 422.
        store.delete(row["storage_key"])
        await ctx.cur.execute(MARK_REMOVED, (ctx.user_id, ctx.now, row["id"]))
        return JSONResponse(
            status_code=422,
            content=error_body(
                refused.code,
                refused.message,
                {"evidenceId": row["id"], "contentType": row["content_type"]},
                ctx.request_id,
            ),
        )
    await ctx.cur.execute(STORED, (row["id"],))
    kept = await ctx.cur.fetchone()
    # 009 T7: a stored file goes to the media gallery.
    await media.send_action(ctx.cur, action, [kept["id"]])
    await _touch(ctx, action["id"])
    await log(ctx, "evidence_add", "action", action["id"], _details(kept))
    return evidence_out(kept)


@router.get(
    "/evidence/{evidence_id}/link",
    response_model=LinkOut,
    response_model_by_alias=True,
    summary="A 5-minute link to a stored file",
)
async def evidence_link(ctx: Context, evidence_id: str, request: Request) -> LinkOut:
    row = await evidence_row(ctx, evidence_id)
    action = await locked(ctx, row["action_id"], lock=False)
    if not (action["can_view"] or covered(ctx, REVIEW, action)):
        raise ApiError(404, "not_found", "Evidence not found")
    return link_to(row, request)


def link_to(row: dict[str, Any], request: Request) -> LinkOut:
    if row["state"] != "stored" or row["storage_key"] is None:
        raise ApiError(409, "not_stored", "The file is not available")
    store = _store(request)
    return LinkOut(url=store.link(row["storage_key"], row["file_name"], row["content_type"]))


@router.post(
    "/evidence/{evidence_id}/remove",
    response_model=EvidenceOut,
    response_model_by_alias=True,
    summary="Remove evidence while the action is being worked",
)
async def remove_evidence(ctx: Context, evidence_id: str, request: Request) -> EvidenceOut:
    row = await evidence_row(ctx, evidence_id)
    return await remove_on(ctx, row, await for_work(ctx, row["action_id"]), request)


async def remove_on(
    ctx: ActionsContext, row: dict[str, Any], action: dict[str, Any], request: Request
) -> EvidenceOut:
    in_status(action, *WORKABLE)
    if row["state"] == "removed":
        return evidence_out(row)
    if row["storage_key"] is not None:
        _store(request).mark_removed(row["storage_key"])
    if row["state"] == "stored" and row["kind"] != "note":
        # 009 T7 (FR-009-13): a removed file leaves the media gallery.
        await media.send_removed(ctx.cur, action["id"], row["id"])
    await ctx.cur.execute(MARK_REMOVED, (ctx.user_id, ctx.now, row["id"]))
    removed = await ctx.cur.fetchone()
    await _touch(ctx, action["id"])
    await log(ctx, "evidence_remove", "action", action["id"], None, _details(removed))
    return evidence_out(removed)
