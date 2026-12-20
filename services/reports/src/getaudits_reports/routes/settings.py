"""Report settings per tenant and per checklist, and their preview (006 T21; FR-006-27; AC-006-14).

Reading needs `report:portal:view`. Saving needs `report:portal:edit`: the tenant's settings on a
capsule with no company, location or checklist limit (they change every report of the tenant), a
checklist's own settings on a capsule that reaches the checklist. Removing a checklist's settings
(archived, never deleted) needs `report:portal:archive` the same way; the checklist then uses
the tenant's settings again.

Each change raises the row's version, writes the activity log and enqueues
`report.settings_changed`, which the reports consumer uses to make the current PDFs again
(FR-006-26) without sending them out again.
"""

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Request
from fastapi.responses import Response
from getaudits_shared import outbox
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

from getaudits_reports import sample
from getaudits_reports.access import VIEW, Context, ReportsContext, path_id
from getaudits_reports.model import (
    DEFAULT_PARTS,
    Part,
    ReportModel,
    ReportSettings,
)
from getaudits_reports.pdf import render

router = APIRouter(tags=["report settings"])

EDIT = "report:portal:edit"
ARCHIVE = "report:portal:archive"
PRODUCER = "reports"
Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class TextIn(_Camel):
    enabled: bool = False
    text: Annotated[str, StringConstraints(max_length=2000)] = ""


class LogoIn(_Camel):
    logo_id: Hex
    placement: Literal["left", "centre", "right"] = "left"


class LogosIn(_Camel):
    primary: LogoIn | None = None
    secondary: LogoIn | None = None


class ReportSettingsIn(_Camel):
    """What a report shows (FR-006-27); missing fields take the defaults."""

    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ] = "Audit report"
    parts: list[Part] = Field(default_factory=lambda: list(DEFAULT_PARTS), min_length=1)
    description: TextIn = Field(default_factory=TextIn)
    confidentiality: TextIn = Field(default_factory=TextIn)
    logos: LogosIn = Field(default_factory=LogosIn)

    @field_validator("parts")
    @classmethod
    def _unique(cls, parts: list[str]) -> list[str]:
        if len(set(parts)) != len(parts):
            raise ValueError("each part may appear once")
        return parts

    def stored(self) -> ReportSettings:
        return ReportSettings.model_validate(self.model_dump(by_alias=True))


class SettingsOut(_Camel):
    """The settings that apply: `isDefault` when nothing was saved, `inherited` when a checklist
    has no settings of its own and uses the tenant's."""

    checklist_id: str | None
    version: int
    settings: ReportSettings
    is_default: bool
    inherited: bool = False


class SettingsList(_Camel):
    items: list[SettingsOut]


async def _row(ctx: ReportsContext, checklist_id: str | None, lock: bool = False) -> dict | None:
    query = (
        sql.SQL("SELECT * FROM reports.settings WHERE checklist_id = %s")
        if checklist_id
        else sql.SQL("SELECT * FROM reports.settings WHERE checklist_id IS NULL")
    )
    if lock:
        query += sql.SQL(" FOR UPDATE")
    await ctx.cur.execute(query, (checklist_id,) if checklist_id else ())
    return await ctx.cur.fetchone()


def _out(row: dict | None, checklist_id: str | None = None, inherited: bool = False) -> SettingsOut:
    if row is None:
        return SettingsOut(
            checklist_id=checklist_id,
            version=1,
            settings=ReportSettings(),
            is_default=True,
            inherited=inherited,
        )
    return SettingsOut(
        checklist_id=checklist_id if inherited else row["checklist_id"],
        version=row["version"],
        settings=ReportSettings.model_validate(row["payload"]),
        is_default=False,
        inherited=inherited,
    )


def _require_all(ctx: ReportsContext, action: str) -> None:
    capsules = ctx.require(action)
    if not any(
        not c.entity_ids and not c.location_ids and not c.limits_checklists for c in capsules
    ):
        raise ApiError(403, "out_of_scope", "Tenant report settings need access to every location")


def _require_checklist(ctx: ReportsContext, action: str, checklist_id: str) -> None:
    capsules = ctx.require(action)
    if not any(not c.limits_checklists or checklist_id in c.checklist_ids for c in capsules):
        raise ApiError(403, "out_of_scope", "This checklist is outside your access")


async def _check_logos(ctx: ReportsContext, body: ReportSettingsIn) -> None:
    ids = [x.logo_id for x in (body.logos.primary, body.logos.secondary) if x is not None]
    if not ids:
        return
    await ctx.cur.execute(
        "SELECT id FROM reports.logos WHERE id = ANY(%s) AND state = 'stored' AND NOT archived",
        (ids,),
    )
    found = {r["id"] for r in await ctx.cur.fetchall()}
    missing = [i for i in ids if i not in found]
    if missing:
        raise ApiError(422, "unknown_logo", "Choose a stored logo", {"logoIds": missing})


async def _changed(ctx: ReportsContext, row: dict, action: str, before: dict | None) -> None:
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.grant.user_id,
        user_name=ctx.grant.user_name or "",
        action=action,
        entity_type="report_settings",
        entity_id=row["id"],
        before=before,
        after={"checklistId": row["checklist_id"], "version": row["version"], **row["payload"]}
        if action != "remove"
        else {"checklistId": row["checklist_id"], "version": row["version"], "archived": True},
        request_id=ctx.request_id,
        schema="reports",
    )
    await outbox.enqueue(
        ctx.cur,
        "reports",
        "report.settings_changed",
        {"checklist_id": row["checklist_id"], "version": row["version"]},
        producer=PRODUCER,
        at=ctx.now,
    )


async def _save(ctx: ReportsContext, checklist_id: str | None, body: ReportSettingsIn) -> dict:
    await _check_logos(ctx, body)
    payload = Jsonb(body.stored().model_dump(by_alias=True))
    row = await _row(ctx, checklist_id, lock=True)
    before = dict(row["payload"]) if row is not None and not row["archived"] else None
    if row is None:
        # The defaults are version 1, so the first saved settings are version 2; a checklist's
        # own settings start at 1 (they replace the tenant's, not the defaults).
        await ctx.cur.execute(
            "INSERT INTO reports.settings (tenant_id, id, checklist_id, version, payload,"
            " updated_by, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING *",
            (
                ctx.tenant_id,
                new_id(),
                checklist_id,
                1 if checklist_id else 2,
                payload,
                ctx.grant.user_id,
                ctx.now,
                ctx.now,
            ),
        )
    else:
        await ctx.cur.execute(
            "UPDATE reports.settings SET payload = %s, version = version + 1, archived = false,"
            " updated_by = %s, updated_at = %s WHERE id = %s RETURNING *",
            (payload, ctx.grant.user_id, ctx.now, row["id"]),
        )
    saved = await ctx.cur.fetchone()
    await _changed(ctx, saved, "update", before)
    return saved


@router.get(
    "/settings",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="The tenant's report settings (FR-006-27)",
)
async def get_settings(ctx: Context) -> SettingsOut:
    ctx.require(VIEW)
    row = await _row(ctx, None)
    return _out(row)


@router.put(
    "/settings",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="Save the tenant's report settings (FR-006-27)",
)
async def put_settings(body: ReportSettingsIn, ctx: Context) -> SettingsOut:
    _require_all(ctx, EDIT)
    return _out(await _save(ctx, None, body))


@router.get(
    "/settings/checklists",
    response_model=SettingsList,
    response_model_by_alias=True,
    summary="Checklists with report settings of their own",
)
async def list_checklist_settings(ctx: Context) -> SettingsList:
    capsules = ctx.require(VIEW)
    await ctx.cur.execute(
        "SELECT * FROM reports.settings WHERE checklist_id IS NOT NULL AND NOT archived"
        " ORDER BY updated_at DESC, id"
    )
    rows = await ctx.cur.fetchall()
    visible = [
        r
        for r in rows
        if any(not c.limits_checklists or r["checklist_id"] in c.checklist_ids for c in capsules)
    ]
    return SettingsList(items=[_out(r) for r in visible])


@router.get(
    "/settings/checklists/{checklist_id}",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="The report settings a checklist uses: its own, else the tenant's",
)
async def get_checklist_settings(checklist_id: str, ctx: Context) -> SettingsOut:
    checklist_id = path_id(checklist_id, "Checklist")
    _require_checklist(ctx, VIEW, checklist_id)
    row = await _row(ctx, checklist_id)
    if row is not None and not row["archived"]:
        return _out(row)
    return _out(await _row(ctx, None), checklist_id, inherited=True)


@router.put(
    "/settings/checklists/{checklist_id}",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="Save a checklist's own report settings (FR-006-27)",
)
async def put_checklist_settings(
    checklist_id: str, body: ReportSettingsIn, ctx: Context
) -> SettingsOut:
    checklist_id = path_id(checklist_id, "Checklist")
    _require_checklist(ctx, EDIT, checklist_id)
    return _out(await _save(ctx, checklist_id, body))


@router.post(
    "/settings/checklists/{checklist_id}/remove",
    response_model=SettingsOut,
    response_model_by_alias=True,
    summary="Remove a checklist's own settings: it uses the tenant's again",
)
async def remove_checklist_settings(checklist_id: str, ctx: Context) -> SettingsOut:
    checklist_id = path_id(checklist_id, "Checklist")
    _require_checklist(ctx, ARCHIVE, checklist_id)
    row = await _row(ctx, checklist_id, lock=True)
    if row is None or row["archived"]:
        raise ApiError(404, "not_found", "This checklist has no settings of its own")
    await ctx.cur.execute(
        "UPDATE reports.settings SET archived = true, version = version + 1, updated_by = %s,"
        " updated_at = %s WHERE id = %s RETURNING *",
        (ctx.grant.user_id, ctx.now, row["id"]),
    )
    removed = await ctx.cur.fetchone()
    await _changed(ctx, removed, "remove", dict(row["payload"]))
    return _out(await _row(ctx, None), checklist_id, inherited=True)


async def _preview(ctx: ReportsContext, body: ReportSettingsIn) -> ReportModel:
    ctx.require(EDIT)
    await _check_logos(ctx, body)
    return await sample.preview(body.stored(), 1)


@router.post(
    "/settings/preview",
    response_model=ReportModel,
    response_model_by_alias=True,
    summary="The report of a sample audit with these settings (FR-006-27)",
)
async def preview(body: ReportSettingsIn, ctx: Context) -> ReportModel:
    return await _preview(ctx, body)


@router.post(
    "/settings/preview/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The sample PDF"}},
    summary="The PDF of a sample audit with these settings",
)
async def preview_pdf(body: ReportSettingsIn, ctx: Context, request: Request) -> Response:
    model = await _preview(ctx, body)
    logos: dict[str, bytes] = {}
    store = request.app.state.blobs
    ids = [x.logo_id for x in (model.logos.primary, model.logos.secondary) if x is not None]
    if ids and store is not None:
        await ctx.cur.execute(
            "SELECT id, storage_key FROM reports.logos WHERE id = ANY(%s)", (ids,)
        )
        for row in await ctx.cur.fetchall():
            data = await asyncio.to_thread(store.get, row["storage_key"])
            if data:
                logos[row["id"]] = data
    pdf = await asyncio.to_thread(render, model, images=lambda f: None, logos=logos)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="preview.pdf"'},
    )
