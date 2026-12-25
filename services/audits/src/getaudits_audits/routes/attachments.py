"""Attachments on audit questions (005 T9; FR-005-12; BR-005-07; AC-005-04, 11; plan A10).

The browser asks for an upload form, sends the file straight to the store, then asks the
service to complete it: the service reads the first bytes and keeps the file only if they show
the type that was declared. Files change only while the audit is in progress; removal hides
the file and tags it for the store's lifecycle rule, it never deletes a stored record.

A photo the browser stamped with date, time and place (009 T15; FR-009-19; plan A10) declares
its original too: the original gets its own upload form and key on the same attachment, is
checked the same way at completion and is read through `link?original=true`.
"""

from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from getaudits_shared.blobs import MAX_SIZE, BlobStore, allowed
from getaudits_shared.errors import ApiError, error_body
from getaudits_shared.filecheck import stored_refusal
from getaudits_shared.ids import new_id
from psycopg import sql

from getaudits_audits import media
from getaudits_audits.access import EDIT, VIEW, AuditsContext, Context, path_id
from getaudits_audits.routes.audits import (
    ATTACHMENT_COLUMNS,
    IN_PROGRESS,
    attachment_out,
    load,
    log,
)
from getaudits_audits.schemas import (
    AttachmentCreated,
    AttachmentIn,
    AttachmentOut,
    LinkOut,
    UploadForm,
)

router = APIRouter(tags=["attachments"])

PER_QUESTION = 20


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "files_unavailable", "File storage is not configured")
    return store


def _question_ids(content: dict[str, Any]) -> set[str]:
    return {
        q["id"]
        for page in content.get("pages", [])
        for section in page.get("sections", [])
        for q in section.get("questions", [])
    }


def _in_progress(audit: dict[str, Any]) -> None:
    if audit["status"] != IN_PROGRESS or audit["archived"]:
        raise ApiError(409, "not_in_progress", "Attachments change only while in progress")


async def _attachment(ctx: AuditsContext, attachment_id: str, action: str) -> tuple[dict, dict]:
    """The attachment and its audit, if the caller may act on the audit; both locked for EDIT."""
    await ctx.cur.execute(
        "SELECT audit_id FROM audits.attachments WHERE id = %s",
        (path_id(attachment_id, "Attachment"),),
    )
    found = await ctx.cur.fetchone()
    if found is None:
        raise ApiError(404, "not_found", "Attachment not found")
    audit = await load(ctx, found["audit_id"], action, lock=action == EDIT)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {columns}, storage_key, original_key, original_content_type"
            " FROM audits.attachments WHERE id = %s{lock}"
        ).format(
            columns=sql.SQL(ATTACHMENT_COLUMNS),
            lock=sql.SQL(" FOR UPDATE" if action == EDIT else ""),
        ),
        (path_id(attachment_id, "Attachment"),),
    )
    return await ctx.cur.fetchone(), audit


def _details(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "attachmentId": row["id"],
        "questionId": row["question_id"],
        "kind": row["kind"],
        "fileName": row["file_name"],
    }


@router.post(
    "/audits/{audit_id}/attachments",
    status_code=201,
    response_model=AttachmentCreated,
    response_model_by_alias=True,
    summary="Add a photo or document to a question: returns the upload form (FR-005-12)",
)
async def add_attachment(
    audit_id: str, body: AttachmentIn, ctx: Context, request: Request
) -> AttachmentCreated:
    ctx.require(EDIT)
    store = _store(request)
    audit = await load(ctx, audit_id, EDIT, lock=True)
    _in_progress(audit)
    declared = [body.content_type] + ([body.original.content_type] if body.original else [])
    for content_type in declared:
        if not allowed(body.kind, content_type):
            raise ApiError(
                422,
                "unsupported_file",
                "Photos must be JPEG, PNG, WebP or HEIC and documents PDF",
                {"kind": body.kind, "contentType": content_type},
            )
    if body.original and body.kind != "photo":
        raise ApiError(
            422,
            "original_not_photo",
            "Only a stamped photo keeps an original",
            {"kind": body.kind},
        )
    if body.question_id not in _question_ids(audit["content"]):
        raise ApiError(
            422, "unknown_question", "No such question", {"questionId": body.question_id}
        )
    await ctx.cur.execute(
        "SELECT count(*) AS n FROM audits.attachments"
        " WHERE audit_id = %s AND question_id = %s AND state <> 'removed'",
        (audit["id"], body.question_id),
    )
    if (await ctx.cur.fetchone())["n"] >= PER_QUESTION:
        raise ApiError(
            422,
            "too_many_attachments",
            f"At most {PER_QUESTION} attachments per question",
            {"questionId": body.question_id},
        )
    attachment_id = new_id()
    key = f"{ctx.tenant_id}/{audit['id']}/{attachment_id}"
    original_key = f"{key}-original" if body.original else None
    await ctx.cur.execute(
        sql.SQL(
            "INSERT INTO audits.attachments (id, tenant_id, audit_id, question_id, kind,"
            " content_type, size, file_name, storage_key, added_by, added_at,"
            " original_key, original_content_type, original_size)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING {columns}"
        ).format(columns=sql.SQL(ATTACHMENT_COLUMNS)),
        (
            attachment_id,
            ctx.tenant_id,
            audit["id"],
            body.question_id,
            body.kind,
            body.content_type,
            body.size,
            body.file_name.strip(),
            key,
            ctx.user_id,
            ctx.now,
            original_key,
            body.original.content_type if body.original else None,
            body.original.size if body.original else None,
        ),
    )
    row = await ctx.cur.fetchone()
    form = store.upload_form(key, body.content_type, MAX_SIZE)
    original_form = (
        UploadForm(**store.upload_form(original_key, body.original.content_type, MAX_SIZE))
        if body.original and original_key
        else None
    )
    return AttachmentCreated(
        attachment=attachment_out(row), upload=UploadForm(**form), original_upload=original_form
    )


@router.post(
    "/attachments/{attachment_id}/complete",
    response_model=AttachmentOut,
    response_model_by_alias=True,
    responses={422: {"description": "The file is not the type it claimed; it was removed"}},
    summary="Check an uploaded file by its content and keep it (AC-005-11)",
)
async def complete_attachment(
    attachment_id: str, ctx: Context, request: Request
) -> AttachmentOut | JSONResponse:
    ctx.require(EDIT)
    store = _store(request)
    row, audit = await _attachment(ctx, attachment_id, EDIT)
    if row["state"] == "stored":
        return attachment_out(row)
    if row["state"] == "removed":
        raise ApiError(409, "removed", "The attachment was removed")
    _in_progress(audit)
    files = [(row["storage_key"], row["content_type"])]
    if row["original_key"]:
        files.append((row["original_key"], row["original_content_type"]))
    heads = [store.head(key) for key, _ in files]
    if not all(heads):
        raise ApiError(409, "upload_missing", "The file has not been uploaded yet")
    refused = next(
        (
            (why, content_type)
            for key, content_type in files
            if (why := stored_refusal(store, key, content_type))
        ),
        None,
    )
    if refused:
        why, wrong_type = refused
        # Keep the refusal: mark the record removed and drop the files, then answer 422.
        for key, _ in files:
            store.delete(key)
        await ctx.cur.execute(
            "UPDATE audits.attachments SET state = 'removed', removed_by = %s, removed_at = %s"
            " WHERE id = %s",
            (ctx.user_id, ctx.now, row["id"]),
        )
        return JSONResponse(
            status_code=422,
            content=error_body(
                why.code,
                why.message,
                {"attachmentId": row["id"], "contentType": wrong_type},
                ctx.request_id,
            ),
        )
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE audits.attachments SET state = 'stored' WHERE id = %s RETURNING {columns}"
        ).format(columns=sql.SQL(ATTACHMENT_COLUMNS)),
        (row["id"],),
    )
    stored = await ctx.cur.fetchone()
    await ctx.cur.execute(
        "UPDATE audits.audits SET updated_at = %s WHERE id = %s", (ctx.now, audit["id"])
    )
    await log(ctx, "attachment_add", audit["id"], _details(stored))
    return attachment_out(stored)


@router.get(
    "/attachments/{attachment_id}/link",
    response_model=LinkOut,
    response_model_by_alias=True,
    summary="A 5-minute link to a stored file, or to the original of a stamped photo",
)
async def attachment_link(
    attachment_id: str,
    ctx: Context,
    request: Request,
    original: bool = Query(default=False, description="The photo as taken, before stamping"),
) -> LinkOut:
    ctx.require(VIEW)
    store = _store(request)
    row, _ = await _attachment(ctx, attachment_id, VIEW)
    if row["state"] != "stored":
        raise ApiError(409, "not_stored", "The file is not available")
    if original:
        if not row["original_key"]:
            raise ApiError(404, "no_original", "This file has no separate original")
        name = f"Original {row['file_name']}"[:255]
        return LinkOut(url=store.link(row["original_key"], name, row["original_content_type"]))
    return LinkOut(url=store.link(row["storage_key"], row["file_name"], row["content_type"]))


@router.post(
    "/attachments/{attachment_id}/remove",
    response_model=AttachmentOut,
    response_model_by_alias=True,
    summary="Remove an attachment while the audit is in progress",
)
async def remove_attachment(attachment_id: str, ctx: Context, request: Request) -> AttachmentOut:
    ctx.require(EDIT)
    store = _store(request)
    row, audit = await _attachment(ctx, attachment_id, EDIT)
    _in_progress(audit)
    if row["state"] == "removed":
        return attachment_out(row)
    was_stored = row["state"] == "stored"
    store.mark_removed(row["storage_key"])
    if row["original_key"]:
        store.mark_removed(row["original_key"])
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE audits.attachments SET state = 'removed', removed_by = %s, removed_at = %s"
            " WHERE id = %s RETURNING {columns}"
        ).format(columns=sql.SQL(ATTACHMENT_COLUMNS)),
        (ctx.user_id, ctx.now, row["id"]),
    )
    removed = await ctx.cur.fetchone()
    await ctx.cur.execute(
        "UPDATE audits.audits SET updated_at = %s WHERE id = %s", (ctx.now, audit["id"])
    )
    await log(ctx, "attachment_remove", audit["id"], None, _details(removed))
    if was_stored:
        # 009 T7 (FR-009-13): a removed file leaves the media gallery.
        await media.send_removed(ctx.cur, audit["id"], [removed["id"]])
    return attachment_out(removed)
