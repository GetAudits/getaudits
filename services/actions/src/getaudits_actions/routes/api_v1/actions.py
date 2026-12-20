"""Public API v1 actions (feature 011 T8; FR-011-20, 21; AC-011-04, 07).

- `POST /v1/actions` raises an ad hoc action at a location, as the product's ad hoc raise does:
  the configuration's priorities, due date, assignee and mandatory field rules apply, assignee
  rules fill in assignees when none are given, and the `raised` event sends the 006
  notifications. Assignees are people by `userId` or third parties by `email` (FR-006-20).
  `configurationId` picks an active configuration; without it the one that applies to ad hoc
  actions is used. `externalReference` keeps the source system's own reference. An
  `Idempotency-Key` makes a retry return the first answer (AC-011-04). Needs
  `action:api:write`, and the location must be in the key's companies and locations.
- `GET /v1/actions` lists actions in the key's scope, newest raised first, paged by cursor,
  with `status`, `locationId`, `companyId`, `externalReference` and `updatedSince` filters.
  Archived actions are listed with `archived: true`, so a copy kept by an incremental load can
  drop them. `GET /v1/actions/{id}` adds the history (the activity log) and the comments.
  Needs `action:api:read`.
- `POST /v1/actions/{id}/comments` adds a comment, kept in the action's activity log as
  `comment` (so it also shows in the product's activity list). Needs `action:api:write`.

A key sees every action in its companies and locations: the product's "only your own actions
without `others`" rule needs a person, and a key is not one. Closing, reviewing, approving and
extensions stay in the product (FR-011-21).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from getaudits_shared.access_grant import GrantCapsule, GrantClaims
from getaudits_shared.activity import write_activity
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.public_api import (
    Cursor,
    CursorPage,
    Idempotency,
    KeyGrant,
    PublicInput,
    PublicModel,
    idempotency_for,
)
from psycopg import AsyncCursor, sql
from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from getaudits_actions import matching
from getaudits_actions.access import FEATURE, ActionsContext, capsule_sql, path_id, request_id_of
from getaudits_actions.platform import Platform
from getaudits_actions.raising import STATUS_NAMES, Actor, Draft, raise_action
from getaudits_actions.routes.actions import _place, assignees_of
from getaudits_actions.routes.configurations import ensure_default
from getaudits_actions.schemas import Assignee, Email, Settings

router = APIRouter(tags=["actions"])
READ, WRITE = "action:api:read", "action:api:write"
NOT_FOUND = "Action not found"
STATUS_CODES = {name: code for code, name in STATUS_NAMES.items()}
HISTORY_LIMIT = 500
Idem = Annotated[Idempotency, Depends(idempotency_for("actions"))]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


# Shapes


class AssigneeIn(PublicInput):
    user_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
    email: Email | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None

    @model_validator(mode="after")
    def _one(self) -> AssigneeIn:
        if (self.user_id is None) == (self.email is None):
            raise ValueError("An assignee is a userId or an email, not both")
        return self


class ActionIn(PublicInput):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    location_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    priority: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    due_at: AwareDatetime | None = None
    assignees: Annotated[list[AssigneeIn], Field(max_length=50)] | None = None
    configuration_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
    custom_fields: dict[str, Any] = Field(default_factory=dict)
    external_reference: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None


class CommentIn(PublicInput):
    text: Text


class PublicAssignee(PublicModel):
    user_id: str | None
    email: str | None
    name: str


class PublicAction(PublicModel):
    id: str
    number: str
    title: str
    description: str
    source: str
    status: str
    archived: bool
    action_type: str | None
    configuration_id: str | None
    priority: str | None
    due_at: datetime | None
    time_zone: str | None
    company_id: str | None
    company_name: str | None
    location_id: str | None
    location_name: str | None
    checklist_id: str | None
    checklist_name: str | None
    audit_id: str | None
    report_no: str | None
    question_text: str | None
    external_reference: str | None
    assignees: list[PublicAssignee]
    raised_by_name: str | None
    raised_at: datetime
    submitted_at: datetime | None
    closed_at: datetime | None
    updated_at: datetime


class HistoryEntry(PublicModel):
    at: datetime
    activity: str
    by_name: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class PublicComment(PublicModel):
    id: str
    at: datetime
    by_name: str | None
    text: str


class PublicActionDetail(PublicAction):
    history: list[HistoryEntry]
    comments: list[PublicComment]


# Access


def capsules_for(grant: GrantClaims, action: str) -> list[GrantCapsule]:
    found = [c for c in grant.capsules if action in c.grants.get(FEATURE, ())]
    if not found:
        raise ApiError(403, "forbidden", "This API key does not have the permission for this")
    return found


def scope_sql(capsules: list[GrantCapsule]) -> sql.Composable:
    return sql.SQL("({})").format(sql.SQL(" OR ").join(capsule_sql(c, "x") for c in capsules))


@asynccontextmanager
async def key_context(request: Request, grant: GrantClaims) -> AsyncIterator[ActionsContext]:
    pool = request.app.state.pool
    if pool is None:
        raise ApiError(503, "no_database", "Database is not configured")
    async with tenant_transaction(pool, grant.tenant_id) as cur:
        yield ActionsContext(grant, cur, request_id_of(request), request.app.state.clock())


async def _load(cur: AsyncCursor, capsules: list[GrantCapsule], action_id: str) -> dict[str, Any]:
    await cur.execute(
        sql.SQL("SELECT x.* FROM actions.actions x WHERE x.id = %s AND {}").format(
            scope_sql(capsules)
        ),
        (path_id(action_id),),
    )
    row = await cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", NOT_FOUND)
    return row


def _out(row: dict[str, Any], assignees: list[dict[str, Any]]) -> PublicAction:
    return PublicAction(
        id=row["id"],
        number=row["number"],
        title=row["title"],
        description=row["description"],
        source=row["source"],
        status=STATUS_NAMES[row["status"]],
        archived=row["archived"],
        action_type=row["action_type"],
        configuration_id=row["configuration_id"],
        priority=row["priority_label"],
        due_at=row["due_at"],
        time_zone=row["time_zone"],
        company_id=row["company_id"],
        company_name=row["company_name"],
        location_id=row["location_id"],
        location_name=row["location_name"],
        checklist_id=row["checklist_id"],
        checklist_name=row["checklist_name"],
        audit_id=row["audit_id"],
        report_no=row["report_no"],
        question_text=row["question_text"],
        external_reference=row["external_reference"],
        assignees=[
            PublicAssignee(user_id=a["user_id"], email=a["email"], name=a["name"])
            for a in assignees
        ],
        raised_by_name=row["raised_by_name"],
        raised_at=row["raised_at"],
        submitted_at=row["submitted_at"],
        closed_at=row["closed_at"],
        updated_at=row["updated_at"],
    )


# Raise


async def _configuration(ctx: ActionsContext, configuration_id: str | None) -> dict[str, Any]:
    if configuration_id is not None:
        await ctx.cur.execute(
            "SELECT * FROM actions.configurations WHERE id = %s AND status = 1",
            (configuration_id,),
        )
        found = await ctx.cur.fetchone()
        if found is None:
            raise ApiError(422, "unknown_configuration", "This action configuration is not active")
        return found
    found = await matching.applying_configuration(ctx.cur, None, [])
    if found is not None:
        return found
    return await ensure_default(
        ctx.cur,
        ctx.tenant_id,
        user_id=ctx.user_id,
        user_name=ctx.user_name,
        request_id=ctx.request_id,
    )


def _priority_id(configuration: dict[str, Any], priority: str | None) -> str | None:
    """A priority by its id or its label (any case); an unknown one is refused by raising."""
    if priority is None:
        return None
    settings = Settings.model_validate(configuration["payload"])
    for choice in settings.priority_choices:
        if priority == choice.id or priority.casefold() == choice.label.casefold():
            return choice.id
    return priority


@router.post(
    "/actions",
    response_model=PublicAction,
    response_model_by_alias=True,
    status_code=201,
    summary="Raise an ad hoc action at a location",
)
async def create_action(
    request: Request, grant: KeyGrant, idem: Idem, body: ActionIn
) -> JSONResponse:
    capsules = capsules_for(grant, WRITE)
    platform = Platform(request.app.state.platform)
    async with key_context(request, grant) as ctx:
        stored = await idem.begin(ctx.cur, ctx.now)
        if stored is not None:
            return stored.response()
        place = await _place(ctx, platform, body.location_id)
        if not any(c.covers_location(place.company_id, place.location_id) for c in capsules):
            raise ApiError(403, "out_of_scope", "This location is outside the key's access")
        configuration = await _configuration(ctx, body.configuration_id)
        assignees = (
            None
            if body.assignees is None
            else [
                Assignee(user_id=a.user_id, name=a.name or "Person")
                if a.user_id
                else Assignee(email=a.email, name=a.name or str(a.email))
                for a in body.assignees
            ]
        )
        draft = Draft(
            source="ad_hoc",
            title=body.title,
            description=body.description,
            priority_id=_priority_id(configuration, body.priority),
            due_at=body.due_at,
            assignees=assignees,
            custom_fields=body.custom_fields,
        )
        raised = await raise_action(
            ctx.cur,
            platform,
            tenant_id=ctx.tenant_id,
            now=ctx.now,
            configuration=configuration,
            place=place,
            audit=None,
            draft=draft,
            actor=Actor(ctx.user_id, ctx.user_name, ctx.request_id),
            strict=True,
        )
        row = raised.row
        if body.external_reference is not None:
            await ctx.cur.execute(
                "UPDATE actions.actions SET external_reference = %s WHERE id = %s RETURNING *",
                (body.external_reference, row["id"]),
            )
            row = await ctx.cur.fetchone()
        content = _out(row, raised.assignees).model_dump(mode="json", by_alias=True)
        await idem.finish(ctx.cur, ctx.now, 201, content)
    return JSONResponse(status_code=201, content=content)


# Read


def _ids(values: list[str] | None, what: str) -> list[str]:
    out = []
    for value in values or []:
        try:
            out.append(path_id(value))
        except ApiError:
            raise ApiError(422, "validation_error", f"{what} must be a 32-character id") from None
    return out


@router.get(
    "/actions",
    response_model=CursorPage[PublicAction],
    response_model_by_alias=True,
    summary="Actions in the key's scope, newest raised first",
)
async def list_actions(
    request: Request,
    grant: KeyGrant,
    cursor: Cursor,
    status: Annotated[list[str] | None, Query(max_length=5)] = None,
    company_id: Annotated[list[str] | None, Query(alias="companyId", max_length=200)] = None,
    location_id: Annotated[list[str] | None, Query(alias="locationId", max_length=200)] = None,
    external_reference: Annotated[
        str | None, Query(alias="externalReference", min_length=1, max_length=200)
    ] = None,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> CursorPage[PublicAction]:
    capsules = capsules_for(grant, READ)
    parts: list[sql.Composable] = [scope_sql(capsules)]
    if status:
        unknown = sorted(set(status) - set(STATUS_CODES))
        if unknown:
            raise ApiError(
                422, "validation_error", "Unknown status", {"allowed": sorted(STATUS_CODES)}
            )
        codes = [STATUS_CODES[s] for s in status]
        parts.append(sql.SQL("x.status = ANY({}::smallint[])").format(sql.Literal(codes)))
    for column, ids in (
        ("company_id", _ids(company_id, "companyId")),
        ("location_id", _ids(location_id, "locationId")),
    ):
        if ids:
            parts.append(
                sql.SQL("x.{}::text = ANY({}::text[])").format(
                    sql.Identifier(column), sql.Literal(ids)
                )
            )
    if external_reference is not None:
        parts.append(sql.SQL("x.external_reference = {}").format(sql.Literal(external_reference)))
    if updated_since is not None:
        if updated_since.tzinfo is None:
            raise ApiError(422, "validation_error", "updatedSince needs a time zone offset")
        parts.append(sql.SQL("x.updated_at >= {}").format(sql.Literal(updated_since)))
    if cursor.after is not None:
        raised, row_id = cursor.after
        try:
            raised_at = datetime.fromisoformat(raised)
        except ValueError:
            raise ApiError(400, "invalid_cursor", "The cursor is not valid") from None
        parts.append(
            sql.SQL("(x.raised_at, x.id) < ({}, {})").format(
                sql.Literal(raised_at), sql.Literal(row_id)
            )
        )
    async with key_context(request, grant) as ctx:
        await ctx.cur.execute(
            sql.SQL(
                "SELECT x.* FROM actions.actions x WHERE {}"
                " ORDER BY x.raised_at DESC, x.id DESC LIMIT {}"
            ).format(sql.SQL(" AND ").join(parts), sql.Literal(cursor.fetch))
        )
        rows = await ctx.cur.fetchall()
        assignees = await assignees_of(ctx.cur, [r["id"] for r in rows[: cursor.limit]])
    return CursorPage[PublicAction].build(
        rows,
        cursor,
        lambda r: _out(r, assignees.get(r["id"], [])),
        lambda r: r["raised_at"].isoformat(),
        lambda r: r["id"],
    )


@router.get(
    "/actions/{action_id}",
    response_model=PublicActionDetail,
    response_model_by_alias=True,
    summary="One action with its history and comments",
)
async def get_action(request: Request, grant: KeyGrant, action_id: str) -> PublicActionDetail:
    capsules = capsules_for(grant, READ)
    async with key_context(request, grant) as ctx:
        row = await _load(ctx.cur, capsules, action_id)
        assignees = await assignees_of(ctx.cur, [row["id"]])
        await ctx.cur.execute(
            "SELECT id, at, action, user_name, before, after FROM actions.activity_log"
            " WHERE entity_type = 'action' AND entity_id = %s ORDER BY at, id LIMIT %s",
            (row["id"], HISTORY_LIMIT),
        )
        log = await ctx.cur.fetchall()
    history = [
        HistoryEntry(
            at=r["at"],
            activity=r["action"],
            by_name=r["user_name"],
            before=r["before"],
            after=r["after"],
        )
        for r in log
        if r["action"] != "comment"
    ]
    comments = [
        PublicComment(id=r["id"], at=r["at"], by_name=r["user_name"], text=r["after"]["text"])
        for r in log
        if r["action"] == "comment"
    ]
    base = _out(row, assignees[row["id"]])
    return PublicActionDetail(**base.model_dump(), history=history, comments=comments)


@router.post(
    "/actions/{action_id}/comments",
    response_model=PublicComment,
    response_model_by_alias=True,
    status_code=201,
    summary="Add a comment to an action",
)
async def add_comment(
    request: Request, grant: KeyGrant, idem: Idem, action_id: str, body: CommentIn
) -> JSONResponse:
    capsules = capsules_for(grant, WRITE)
    async with key_context(request, grant) as ctx:
        stored = await idem.begin(ctx.cur, ctx.now)
        if stored is not None:
            return stored.response()
        row = await _load(ctx.cur, capsules, action_id)
        if row["archived"]:
            raise ApiError(409, "action_archived", "Comments cannot be added to an archived action")
        comment_id = await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            action="comment",
            entity_type="action",
            entity_id=row["id"],
            before=None,
            after={"text": body.text},
            request_id=ctx.request_id,
            schema="actions",
            user_name=ctx.user_name,
        )
        # The change time moves, so an incremental load picks up the new comment.
        await ctx.cur.execute(
            "UPDATE actions.actions SET updated_at = %s WHERE id = %s", (ctx.now, row["id"])
        )
        await ctx.cur.execute(
            "SELECT id, at, user_name FROM actions.activity_log WHERE id = %s", (comment_id,)
        )
        made = await ctx.cur.fetchone()
        content = PublicComment(
            id=made["id"], at=made["at"], by_name=made["user_name"], text=body.text
        ).model_dump(mode="json", by_alias=True)
        await idem.finish(ctx.cur, ctx.now, 201, content)
    return JSONResponse(status_code=201, content=content)
