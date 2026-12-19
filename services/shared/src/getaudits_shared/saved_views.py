"""Saved views of list screens (006 plan A23; FR-006-29).

A saved view is a named set of a list's filters, columns and sort, kept per service in its own
schema (`<schema>.saved_views`). It is private to its owner unless shared with the tenant; only
the owner changes or archives it (views are archived, never deleted: constitution Article 4).
Every create, update and archive writes the service's activity log.

`upgrade_sql` adds the table to a service's schema; `make_router` gives the service its
`/views` routes, given its context dependency and the action that lets a person see the list.
"""

# No `from __future__ import annotations`: FastAPI reads the route annotations, and the
# context dependency is only known inside make_router.
import json
import re
from datetime import datetime
from typing import Annotated, Any, Protocol

from fastapi import APIRouter, Depends, Query
from psycopg import AsyncCursor, errors
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.alias_generators import to_camel

from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id

_PLAIN = re.compile(r"^[a-z][a-z_]{0,30}$")
MAX_QUERY_CHARS = 4000
SETTING = "current_setting('app.tenant_id', true)"
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def _plain(*names: str) -> None:
    for name in names:
        if not _PLAIN.fullmatch(name):
            raise ValueError("names must be plain lowercase identifiers")


def upgrade_sql(schema: str, owner: str, app: str) -> list[str]:
    _plain(schema, owner, app)
    policy = f"USING (tenant_id = {SETTING}) WITH CHECK (tenant_id = {SETTING})"
    return [
        f"SET LOCAL ROLE {owner}",
        f"""
        CREATE TABLE {schema}.saved_views (
          id char(32) PRIMARY KEY CHECK (id ~ '^[0-9a-f]{{32}}$'),
          tenant_id char(32) NOT NULL CHECK (tenant_id ~ '^[0-9a-f]{{32}}$'),
          owner_id char(32) NOT NULL CHECK (owner_id ~ '^[0-9a-f]{{32}}$'),
          owner_name text NOT NULL DEFAULT '',
          list text NOT NULL CHECK (list ~ '^[a-z][a-z_]{{0,30}}$'),
          name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
          query jsonb NOT NULL CHECK (jsonb_typeof(query) = 'object'),
          shared boolean NOT NULL DEFAULT false,
          status smallint NOT NULL DEFAULT 1 CHECK (status IN (1, 2)),
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        )
        """,
        f"CREATE UNIQUE INDEX saved_views_name ON {schema}.saved_views"
        " (tenant_id, owner_id, list, lower(name)) WHERE status = 1",
        f"CREATE INDEX saved_views_list ON {schema}.saved_views (tenant_id, list) WHERE status = 1",
        f"ALTER TABLE {schema}.saved_views ENABLE ROW LEVEL SECURITY",
        f"ALTER TABLE {schema}.saved_views FORCE ROW LEVEL SECURITY",
        f"CREATE POLICY tenant_isolation ON {schema}.saved_views TO {app} {policy}",
        f"GRANT SELECT, INSERT, UPDATE ON {schema}.saved_views TO {app}",
        "RESET ROLE",
    ]


def downgrade_sql(schema: str, owner: str) -> list[str]:
    _plain(schema, owner)
    return [f"SET LOCAL ROLE {owner}", f"DROP TABLE {schema}.saved_views", "RESET ROLE"]


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ViewChange(_Camel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    name: Name
    query: dict[str, Any] = Field(default_factory=dict)
    shared: bool = False

    @field_validator("query")
    @classmethod
    def _small(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value)) > MAX_QUERY_CHARS:
            raise ValueError(f"a view holds at most {MAX_QUERY_CHARS} characters of settings")
        return value


class ViewIn(ViewChange):
    list: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]{0,30}$")]


class ViewOut(_Camel):
    id: str
    list: str
    name: str
    query: dict[str, Any]
    shared: bool
    mine: bool
    owner_name: str
    updated_at: datetime


class ViewContext(Protocol):
    cur: AsyncCursor
    request_id: str | None

    @property
    def tenant_id(self) -> str: ...

    @property
    def user_id(self) -> str: ...

    @property
    def user_name(self) -> str: ...

    def require(self, action: str) -> Any: ...


_COLUMNS = "id, list, name, query, shared, owner_id, owner_name, updated_at"


def _out(row: dict[str, Any], user_id: str) -> ViewOut:
    return ViewOut(
        id=row["id"],
        list=row["list"],
        name=row["name"],
        query=row["query"],
        shared=row["shared"],
        mine=row["owner_id"] == user_id,
        owner_name=row["owner_name"],
        updated_at=row["updated_at"],
    )


def make_router(schema: str, lists: tuple[str, ...], context: Any, view_action: str) -> APIRouter:
    """`/views` routes for a service. `context` is the service's context dependency."""
    _plain(schema)
    table = f"{schema}.saved_views"
    router = APIRouter(prefix="/views", tags=["saved views"])
    # The service context commits before the response is sent (#236).
    Ctx = Annotated[Any, Depends(context, scope="function")]  # noqa: N806  (a type alias)

    def _list(name: str) -> str:
        if name not in lists:
            raise ApiError(422, "unknown_list", "Choose a list this service has")
        return name

    async def _log(ctx: ViewContext, action: str, view_id: str, before, after) -> None:
        await write_activity(
            ctx.cur,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            action=action,
            entity_type="saved_view",
            entity_id=view_id,
            before=before,
            after=after,
            request_id=ctx.request_id,
            schema=schema,
            user_name=ctx.user_name,
        )

    async def _own(ctx: ViewContext, view_id: str) -> dict[str, Any]:
        await ctx.cur.execute(
            f"SELECT {_COLUMNS} FROM {table} WHERE id = %s AND status = 1 FOR UPDATE",  # noqa: S608  (fixed names)
            (view_id,),
        )
        row = await ctx.cur.fetchone()
        if row is None or (row["owner_id"] != ctx.user_id and not row["shared"]):
            raise ApiError(404, "not_found", "Saved view not found")
        if row["owner_id"] != ctx.user_id:
            raise ApiError(403, "not_owner", "Only the person who saved this view can change it")
        return row

    @router.get("", response_model=list[ViewOut], response_model_by_alias=True)
    async def list_views(ctx: Ctx, list_name: Annotated[str, Query(alias="list")]) -> Any:
        """Your views and those shared with everyone, by name."""
        ctx.require(view_action)
        await ctx.cur.execute(
            f"SELECT {_COLUMNS} FROM {table} WHERE list = %s AND status = 1"  # noqa: S608  (fixed names)
            " AND (owner_id = %s OR shared) ORDER BY lower(name), id",
            (_list(list_name), ctx.user_id),
        )
        return [_out(r, ctx.user_id) for r in await ctx.cur.fetchall()]

    @router.post("", response_model=ViewOut, response_model_by_alias=True, status_code=201)
    async def create_view(ctx: Ctx, body: ViewIn) -> Any:
        ctx.require(view_action)
        view_id = new_id()
        try:
            await ctx.cur.execute(
                f"INSERT INTO {table} (id, tenant_id, owner_id, owner_name, list, name, query,"  # noqa: S608  (fixed names)
                " shared) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
                f" RETURNING {_COLUMNS}",
                (
                    view_id,
                    ctx.tenant_id,
                    ctx.user_id,
                    ctx.user_name,
                    _list(body.list),
                    body.name,
                    Jsonb(body.query),
                    body.shared,
                ),
            )
        except errors.UniqueViolation as exc:
            raise ApiError(409, "name_taken", "You already have a view with this name") from exc
        row = await ctx.cur.fetchone()
        await _log(ctx, "create", view_id, None, {"name": body.name, "shared": body.shared})
        return _out(row, ctx.user_id)

    @router.put("/{view_id}", response_model=ViewOut, response_model_by_alias=True)
    async def update_view(ctx: Ctx, view_id: str, body: ViewChange) -> Any:
        ctx.require(view_action)
        before = await _own(ctx, view_id)
        try:
            await ctx.cur.execute(
                f"UPDATE {table} SET name = %s, query = %s, shared = %s, updated_at = now()"  # noqa: S608  (fixed names)
                f" WHERE id = %s RETURNING {_COLUMNS}",
                (body.name, Jsonb(body.query), body.shared, before["id"]),
            )
        except errors.UniqueViolation as exc:
            raise ApiError(409, "name_taken", "You already have a view with this name") from exc
        row = await ctx.cur.fetchone()
        await _log(
            ctx,
            "update",
            before["id"],
            {"name": before["name"], "shared": before["shared"]},
            {"name": body.name, "shared": body.shared},
        )
        return _out(row, ctx.user_id)

    @router.post("/{view_id}/archive", response_model=ViewOut, response_model_by_alias=True)
    async def archive_view(ctx: Ctx, view_id: str) -> Any:
        ctx.require(view_action)
        before = await _own(ctx, view_id)
        await ctx.cur.execute(
            f"UPDATE {table} SET status = 2, updated_at = now() WHERE id = %s"  # noqa: S608  (fixed names)
            f" RETURNING {_COLUMNS}",
            (before["id"],),
        )
        row = await ctx.cur.fetchone()
        await _log(ctx, "archive", before["id"], {"name": before["name"]}, None)
        return _out(row, ctx.user_id)

    return router
