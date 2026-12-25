"""Report logos: PNG or JPEG up to 1 MB (006 T21; FR-006-27; plan A16).

The browser asks for an upload form, sends the file straight to the store, then asks the
service to complete it: the service reads the first bytes and keeps the file only if they show
the declared type (as audit attachments, 005 T9). Adding and completing need
`report:portal:edit`, archiving `report:portal:archive`; a logo that report settings still use
cannot be archived. Nothing is deleted: an archived or refused logo is `removed`.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from getaudits_shared.activity import write_activity
from getaudits_shared.blobs import BlobStore
from getaudits_shared.errors import ApiError, error_body
from getaudits_shared.filecheck import stored_refusal
from getaudits_shared.ids import new_id
from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from getaudits_reports.access import VIEW, Context, ReportsContext, path_id
from getaudits_reports.routes.settings import ARCHIVE, EDIT

router = APIRouter(tags=["report settings"])

MAX_LOGO = 1024 * 1024
RETURNING = sql.SQL("id, file_name, content_type, size_bytes, state, created_at")


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class LogoNew(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    file_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]
    content_type: Literal["image/png", "image/jpeg"]
    size: int = Field(ge=1, le=MAX_LOGO)


class LogoOut(_Camel):
    id: str
    file_name: str
    content_type: str
    size: int
    state: str
    created_at: datetime


class UploadForm(_Camel):
    """Post the file as multipart form data to `url` with these fields, the file last."""

    url: str
    fields: dict[str, str]


class LogoCreated(_Camel):
    logo: LogoOut
    upload: UploadForm


class LogoList(_Camel):
    items: list[LogoOut]


class LogoLink(_Camel):
    url: str


def _out(row: dict) -> LogoOut:
    return LogoOut(
        id=row["id"],
        file_name=row["file_name"],
        content_type=row["content_type"],
        size=row["size_bytes"],
        state=row["state"],
        created_at=row["created_at"],
    )


def _store(request: Request) -> BlobStore:
    store = request.app.state.blobs
    if store is None:
        raise ApiError(503, "storage_unavailable", "The report store is not configured")
    return store


async def _logo(ctx: ReportsContext, logo_id: str, lock: bool = False) -> dict:
    await ctx.cur.execute(
        sql.SQL("SELECT * FROM reports.logos WHERE id = %s")
        + (sql.SQL(" FOR UPDATE") if lock else sql.SQL("")),
        (path_id(logo_id, "Logo"),),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Logo not found")
    return row


async def _log(ctx: ReportsContext, action: str, row: dict) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.grant.user_id,
        user_name=ctx.grant.user_name or "",
        action=action,
        entity_type="report_logo",
        entity_id=row["id"],
        before=None,
        after={"fileName": row["file_name"], "state": row["state"]},
        request_id=ctx.request_id,
        schema="reports",
    )


@router.post(
    "/logos",
    status_code=201,
    response_model=LogoCreated,
    response_model_by_alias=True,
    summary="Add a report logo: returns the upload form (FR-006-27)",
)
async def create_logo(body: LogoNew, ctx: Context, request: Request) -> LogoCreated:
    ctx.require(EDIT)
    store = _store(request)
    logo_id = new_id()
    key = f"{ctx.tenant_id}/logos/{logo_id}"
    await ctx.cur.execute(
        sql.SQL(
            "INSERT INTO reports.logos (tenant_id, id, storage_key, content_type, size_bytes,"
            " file_name, created_by, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING {}"
        ).format(RETURNING),
        (
            ctx.tenant_id,
            logo_id,
            key,
            body.content_type,
            body.size,
            body.file_name,
            ctx.grant.user_id,
            ctx.now,
        ),
    )
    row = await ctx.cur.fetchone()
    form = store.upload_form(key, body.content_type, MAX_LOGO)
    return LogoCreated(logo=_out(row), upload=UploadForm(**form))


@router.post(
    "/logos/{logo_id}/complete",
    response_model=LogoOut,
    response_model_by_alias=True,
    responses={422: {"description": "The file is not the type it claimed; it was removed"}},
    summary="Check an uploaded logo by its content and keep it",
)
async def complete_logo(logo_id: str, ctx: Context, request: Request) -> LogoOut | JSONResponse:
    ctx.require(EDIT)
    store = _store(request)
    row = await _logo(ctx, logo_id, lock=True)
    if row["state"] == "stored":
        return _out(row)
    if row["state"] == "removed":
        raise ApiError(409, "removed", "The logo was removed")
    head = store.head(row["storage_key"])
    if not head:
        raise ApiError(409, "upload_missing", "The file has not been uploaded yet")
    refused = stored_refusal(store, row["storage_key"], row["content_type"])
    if refused:
        store.delete(row["storage_key"])
        await ctx.cur.execute(
            "UPDATE reports.logos SET state = 'removed' WHERE id = %s", (row["id"],)
        )
        return JSONResponse(
            status_code=422,
            content=error_body(
                refused.code,
                refused.message,
                {"logoId": row["id"], "contentType": row["content_type"]},
                ctx.request_id,
            ),
        )
    await ctx.cur.execute(
        sql.SQL("UPDATE reports.logos SET state = 'stored' WHERE id = %s RETURNING {}").format(
            RETURNING
        ),
        (row["id"],),
    )
    stored = await ctx.cur.fetchone()
    await _log(ctx, "create", stored)
    return _out(stored)


@router.get(
    "/logos",
    response_model=LogoList,
    response_model_by_alias=True,
    summary="Stored report logos",
)
async def list_logos(ctx: Context) -> LogoList:
    ctx.require(VIEW)
    await ctx.cur.execute(
        sql.SQL(
            "SELECT {} FROM reports.logos"
            " WHERE state = 'stored' AND NOT archived ORDER BY created_at DESC, id"
        ).format(RETURNING)
    )
    return LogoList(items=[_out(r) for r in await ctx.cur.fetchall()])


@router.get(
    "/logos/{logo_id}/link",
    response_model=LogoLink,
    response_model_by_alias=True,
    summary="A 5-minute link to a stored logo",
)
async def logo_link(logo_id: str, ctx: Context, request: Request) -> LogoLink:
    ctx.require(VIEW)
    store = _store(request)
    row = await _logo(ctx, logo_id)
    if row["state"] != "stored" or row["archived"]:
        raise ApiError(409, "not_stored", "The logo is not available")
    return LogoLink(url=store.link(row["storage_key"], row["file_name"], row["content_type"]))


@router.post(
    "/logos/{logo_id}/archive",
    response_model=LogoOut,
    response_model_by_alias=True,
    summary="Archive a logo no report settings use",
)
async def archive_logo(logo_id: str, ctx: Context, request: Request) -> LogoOut:
    ctx.require(ARCHIVE)
    row = await _logo(ctx, logo_id, lock=True)
    if row["state"] == "removed":
        return _out(row)
    await ctx.cur.execute(
        "SELECT 1 FROM reports.settings WHERE NOT archived AND ("
        " payload #>> '{logos,primary,logoId}' = %s"
        " OR payload #>> '{logos,secondary,logoId}' = %s) LIMIT 1",
        (row["id"], row["id"]),
    )
    if await ctx.cur.fetchone() is not None:
        raise ApiError(409, "logo_in_use", "Report settings still use this logo")
    store = request.app.state.blobs
    if store is not None:
        store.mark_removed(row["storage_key"])
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE reports.logos SET state = 'removed', archived = true WHERE id = %s RETURNING {}"
        ).format(RETURNING),
        (row["id"],),
    )
    removed = await ctx.cur.fetchone()
    await _log(ctx, "archive", removed)
    return _out(removed)
