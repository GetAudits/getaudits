"""Convert document (feature 010 T6; FR-010-08, 09; AC-010-03; plan A4, A5, A8).

Two steps. `POST /conversions` checks the files the browser is about to send (type and size,
FR-010-08), records the conversion and returns one presigned upload per file under
`uploads/<tenant>/<conversion>/`. `POST /conversions/{id}/draft` checks the uploaded bytes again
(type by content, size, PDF pages), sends the document to the model (a PDF or photos inline, a
Word file as its text) and returns a checklist draft with the items the model could not read
and their pages. Nothing is saved as a checklist here; the author saves the draft through forms
(T5), which labels it an AI draft.

Uploaded files are deleted once the conversion finishes, and are never attached to a checklist;
the bucket's lifecycle rule removes any left under `uploads/` (T10), and the conversion row says
when they expire (24 hours) and when they were deleted (FR-010-09).
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from getaudits_shared.blobs import BlobStore
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.industries import INDUSTRIES, IndustryId
from getaudits_shared.wording import wording_problems
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

from getaudits_copilot import documents, drafts, prompts
from getaudits_copilot.access import CHECKLISTS, CREATE_CHECKLIST, Context, CopilotContext
from getaudits_copilot.guard import before_model, refuse
from getaudits_copilot.routes.drafts import Camel, DraftOut, draft_out, draft_with_one_retry
from getaudits_copilot.routes.settings import ensure_ai_on

router = APIRouter(tags=["ai conversions"])

EXPIRES = timedelta(hours=24)
MAX_UNREADABLE = 100
_ID = r"^[0-9a-f]{32}$"

_UNREADABLE = {
    "type": "object",
    "properties": {
        "page": {"type": ["integer", "null"]},
        "text": {"type": "string"},
    },
    "required": ["page", "text"],
    "additionalProperties": False,
}
CONVERT_SCHEMA: dict[str, Any] = {
    **drafts.DRAFT_SCHEMA,
    "properties": {
        **drafts.DRAFT_SCHEMA["properties"],
        "unreadable": {"type": "array", "items": _UNREADABLE},
    },
    "required": [*drafts.DRAFT_SCHEMA["required"], "unreadable"],
}

FileName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class FileIn(Camel):
    file_name: FileName
    content_type: Annotated[str, StringConstraints(max_length=200)]
    size: int


class ConversionIn(Camel):
    files: Annotated[list[FileIn], Field(min_length=1, max_length=documents.MAX_PHOTOS)]


class UploadOut(Camel):
    key: str
    file_name: str
    upload: dict[str, Any]


class ConversionOut(Camel):
    id: str
    kind: documents.Kind
    expires_at: datetime
    uploads: list[UploadOut]


class ConvertIn(Camel):
    industry: IndustryId | None = None
    scoring: Literal["pass_fail", "graded", "none"] = "pass_fail"


class UnreadableOut(Camel):
    page: int | None
    text: str


class ConvertedOut(DraftOut):
    # FR-010-09: shown under "Could not read", with their page.
    unreadable: list[UnreadableOut]


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "files_unavailable", "File uploads are not available right now")
    return store


def _specs(files: list[dict[str, Any]]) -> list[documents.FileSpec]:
    return [documents.FileSpec(f["name"], f["contentType"], f["size"]) for f in files]


def _bad_files(exc: documents.DocumentError) -> ApiError:
    return ApiError(422, exc.code, exc.message)


@router.post(
    "/conversions",
    status_code=201,
    response_model=ConversionOut,
    response_model_by_alias=True,
    summary="Start converting a document: check the files and get upload forms",
)
async def start_conversion(body: ConversionIn, ctx: Context, request: Request) -> ConversionOut:
    ctx.require(CHECKLISTS, CREATE_CHECKLIST)
    await ensure_ai_on(ctx)
    specs = [documents.FileSpec(f.file_name, f.content_type, f.size) for f in body.files]
    try:
        kind = documents.kind_of(specs)
    except documents.DocumentError as exc:
        raise _bad_files(exc) from exc
    store = _store(request)
    cid = new_id()
    files = [
        {
            "key": f"uploads/{ctx.tenant_id}/{cid}/{n}",
            "name": s.name,
            "contentType": s.content_type,
            "size": s.size,
        }
        for n, s in enumerate(specs, start=1)
    ]
    expires = ctx.now + EXPIRES
    await ctx.cur.execute(
        "INSERT INTO copilot.conversions (id, tenant_id, user_id, files, created_at, expires_at)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        (cid, ctx.tenant_id, ctx.grant.user_id, Jsonb(files), ctx.now, expires),
    )
    uploads = [
        UploadOut(
            key=f["key"],
            file_name=f["name"],
            upload=store.upload_form(
                f["key"], f["contentType"], documents.LIMITS[f["contentType"]]
            ),
        )
        for f in files
    ]
    return ConversionOut(id=cid, kind=kind, expires_at=expires, uploads=uploads)


def _blocks(kind: documents.Kind, files: list[dict[str, Any]], data: list[bytes]) -> list[dict]:
    """The document as message content: a PDF or photos inline, a Word file as its text."""
    if kind == "word":
        text = documents.word_text(data[0])
        return [
            {
                "type": "text",
                "text": "The Word document's text follows. Lines starting with # are headings"
                " and table cells are separated by |.\n<document>\n" + text + "\n</document>",
            }
        ]
    if kind == "pdf":
        documents.check_pdf(_specs(files)[0], data[0])
        return [
            {
                "type": "document",
                "source": {
                    "type": "base64",
                    "media_type": documents.PDF,
                    "data": base64.b64encode(data[0]).decode(),
                },
            }
        ]
    blocks: list[dict] = []
    for n, (f, raw) in enumerate(zip(files, data, strict=True), start=1):
        blocks += [
            {"type": "text", "text": f"Photo {n}"},
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": f["contentType"],
                    "data": base64.b64encode(raw).decode(),
                },
            },
        ]
    return blocks


def _ask(body: ConvertIn) -> str:
    lines = ["Convert this document into a checklist draft."]
    if body.industry:
        lines.append(f"Industry: {INDUSTRIES[body.industry]}.")
    lines.append(prompts.SCORING[body.scoring])
    return "\n".join(lines)


def _unreadable(raw: Any, pages: int | None) -> list[UnreadableOut]:
    """The items the model could not read, each with a page inside the document or none."""
    if not isinstance(raw, list):
        raise drafts.DraftError(["unreadable must be a list"])
    out: list[UnreadableOut] = []
    for item in raw[:MAX_UNREADABLE]:
        if not isinstance(item, dict):
            continue
        text = " ".join(str(item.get("text", "")).split())[:300]
        page = item.get("page")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            page = None
        if pages is not None and page is not None and page > pages:
            page = None
        out.append(UnreadableOut(page=page, text=text or "Unreadable item"))
    problems = [m for _, m in wording_problems(u.text for u in out)]
    if problems:
        raise drafts.DraftError(problems)
    return out


async def _finish(ctx: CopilotContext, store: BlobStore, row: dict, status: str) -> None:
    """The conversion is over: its files are deleted now, not kept for 24 hours (FR-010-09)."""
    for f in row["files"]:
        store.delete(f["key"])
    await ctx.cur.execute(
        "UPDATE copilot.conversions SET status = %s, finished_at = %s, files_deleted_at = %s"
        " WHERE id = %s",
        (status, ctx.now, ctx.now, row["id"]),
    )


@router.post(
    "/conversions/{conversion_id}/draft",
    response_model=ConvertedOut,
    response_model_by_alias=True,
    summary="Convert the uploaded document into a checklist draft (nothing is saved)",
    responses={
        409: {"description": "A file is not uploaded yet, or the conversion has finished"},
        410: {"description": "The conversion expired; its files are gone"},
        422: {"description": "A file cannot be converted, or no draft passed the checks"},
    },
)
async def convert(
    conversion_id: Annotated[str, StringConstraints(pattern=_ID)],
    body: ConvertIn,
    ctx: Context,
    request: Request,
) -> ConvertedOut | JSONResponse:
    ctx.require(CHECKLISTS, CREATE_CHECKLIST)
    await ctx.cur.execute(
        "SELECT id, user_id, files, status, expires_at FROM copilot.conversions"
        " WHERE id = %s FOR UPDATE",
        (conversion_id,),
    )
    row = await ctx.cur.fetchone()
    if row is None or row["user_id"] != ctx.grant.user_id:
        raise ApiError(404, "not_found", "Conversion not found")
    if row["status"] != "waiting":
        raise ApiError(409, "conversion_finished", "This document has already been converted.")
    if ctx.now >= row["expires_at"]:
        raise ApiError(410, "conversion_expired", "This upload has expired. Upload it again.")
    await before_model(ctx, request)
    store = _store(request)
    files = row["files"]
    specs = _specs(files)
    data: list[bytes] = []
    for spec, f in zip(specs, files, strict=True):
        got = store.get(f["key"])
        if got is None:
            raise ApiError(409, "upload_missing", f"{spec.name} has not been uploaded yet.")
        data.append(got)
    kind = documents.kind_of(specs)
    try:
        for spec, raw in zip(specs, data, strict=True):
            documents.check_content(spec, raw)
        content = _blocks(kind, files, data)
    except documents.DocumentError as exc:
        await _finish(ctx, store, row, "failed")
        return refuse(request, 422, exc.code, exc.message)
    pages = len(files) if kind == "photos" else None
    if kind == "pdf":
        pages = documents.pdf_pages(data[0])

    def build(raw: dict[str, Any]) -> ConvertedOut:
        unreadable = _unreadable(raw.pop("unreadable", []), pages)
        return ConvertedOut(**draft_out(drafts.to_content(raw)), unreadable=unreadable)

    result = await draft_with_one_retry(
        ctx,
        request,
        system=prompts.CONVERT_SYSTEM,
        messages=[{"role": "user", "content": [*content, {"type": "text", "text": _ask(body)}]}],
        schema=CONVERT_SCHEMA,
        build=build,
    )
    if isinstance(result, JSONResponse) and result.status_code == 503:
        # The model could not be reached: the files stay so the person can try again.
        return result
    await _finish(ctx, store, row, "failed" if isinstance(result, JSONResponse) else "converted")
    return result
