"""Attachments on audit questions (005 T9; FR-005-12; BR-005-07; AC-005-04, 11; plan A10).

The browser asks for an upload form, sends the file straight to the store, then asks the
service to complete it: the service reads the first bytes and keeps the file only if they show
the type that was declared. Files change only while the audit is in progress; removal hides
the file and tags it for the store's lifecycle rule, it never deletes a stored record.
"""

from email.parser import BytesParser
from email.policy import HTTP
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from getaudits_shared.errors import ApiError, error_body
from getaudits_shared.ids import new_id
from psycopg import sql

from getaudits_audits.access import EDIT, VIEW, AuditsContext, Context, path_id
from getaudits_audits.blobs import MAX_SIZE, BlobStore, LocalBlobStore, allowed, sniff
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
local_router = APIRouter(tags=["local-files"], include_in_schema=False)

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
        sql.SQL("SELECT {columns}, storage_key FROM audits.attachments WHERE id = %s{lock}").format(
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
    if not allowed(body.kind, body.content_type):
        raise ApiError(
            422,
            "unsupported_file",
            "Photos must be JPEG, PNG, WebP or HEIC and documents PDF",
            {"kind": body.kind, "contentType": body.content_type},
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
    await ctx.cur.execute(
        sql.SQL(
            "INSERT INTO audits.attachments (id, tenant_id, audit_id, question_id, kind,"
            " content_type, size, file_name, storage_key, added_by, added_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {columns}"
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
        ),
    )
    row = await ctx.cur.fetchone()
    form = store.upload_form(key, body.content_type, MAX_SIZE)
    return AttachmentCreated(attachment=attachment_out(row), upload=UploadForm(**form))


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
    head = store.head(row["storage_key"])
    if not head:
        raise ApiError(409, "upload_missing", "The file has not been uploaded yet")
    if sniff(head) != row["content_type"]:
        # Keep the refusal: mark the record removed and drop the file, then answer 422.
        store.delete(row["storage_key"])
        await ctx.cur.execute(
            "UPDATE audits.attachments SET state = 'removed', removed_by = %s, removed_at = %s"
            " WHERE id = %s",
            (ctx.user_id, ctx.now, row["id"]),
        )
        return JSONResponse(
            status_code=422,
            content=error_body(
                "unsupported_file",
                "The file's content does not match its type",
                {"attachmentId": row["id"], "contentType": row["content_type"]},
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
    summary="A 5-minute link to a stored file",
)
async def attachment_link(attachment_id: str, ctx: Context, request: Request) -> LinkOut:
    ctx.require(VIEW)
    store = _store(request)
    row, _ = await _attachment(ctx, attachment_id, VIEW)
    if row["state"] != "stored":
        raise ApiError(409, "not_stored", "The file is not available")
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
    store.mark_removed(row["storage_key"])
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
    return attachment_out(removed)


# Local runs only: registered when the app has a LocalBlobStore, never in AWS.


def _multipart(content_type: str, body: bytes) -> tuple[dict[str, str], bytes | None, str]:
    """Form fields, the file's bytes and the file's declared type, from a multipart body."""
    message = BytesParser(policy=HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body
    )
    if not message.is_multipart():
        raise ValueError("not multipart")
    fields: dict[str, str] = {}
    data: bytes | None = None
    file_type = ""
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if part.get_filename() is not None:
            data, file_type = payload, part.get_content_type()
        elif name:
            fields[str(name)] = payload.decode()
    return fields, data, file_type


@local_router.post("/local-files/upload", status_code=204)
async def local_upload(request: Request) -> Response:
    store: LocalBlobStore = request.app.state.blobs
    try:
        fields, data, file_type = _multipart(
            request.headers.get("content-type", ""), await request.body()
        )
    except ValueError as exc:
        raise ApiError(400, "bad_upload", "Send the file as multipart form data") from exc
    try:
        key, content_type, max_size = store.check_upload(fields)
    except ValueError as exc:
        raise ApiError(403, "forbidden", "The upload form is not valid") from exc
    if not data or len(data) > max_size or file_type != content_type:
        raise ApiError(400, "bad_upload", "The file is empty, too big or of another type")
    store.write(key, data)
    return Response(status_code=204)


@local_router.get("/local-files/{key:path}")
async def local_download(key: str, request: Request) -> Response:
    store: LocalBlobStore = request.app.state.blobs
    query = request.url.query
    try:
        data = store.read(key) if store.check_link(key, query) else None
    except ValueError:
        data = None
    if data is None:
        raise ApiError(403, "forbidden", "The link is not valid")
    content_type, disposition = store.link_headers(query)
    return Response(
        content=data,
        media_type=content_type,
        headers={"content-disposition": disposition, "cache-control": "private, no-store"},
    )
