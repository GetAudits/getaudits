"""Action configurations (006 T6; FR-006-04, FR-006-23; BR-006-04; plan A5, A6, A9).

Every save makes a new version and keeps the old one in `configuration_versions`, so an action
always answers to the version it was raised under. One active configuration is the default; it
cannot be archived, and `ensure-default` creates it once (spec Q12).
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from getaudits_shared.pagination import Page, PageParams
from psycopg import AsyncCursor, sql
from psycopg.types.json import Jsonb

from getaudits_actions import matching
from getaudits_actions.access import (
    CREATE,
    SETTINGS_ARCHIVE,
    SETTINGS_CREATE,
    SETTINGS_EDIT,
    SETTINGS_VIEW,
    ActionsContext,
    Context,
    path_id,
)
from getaudits_actions.routes.common import (
    ACTIVE,
    ARCHIVED,
    STATUS_CODES,
    STATUS_NAMES,
    activity_page,
    like,
    log,
)
from getaudits_actions.schemas import (
    ActivityOut,
    ConfigurationChange,
    ConfigurationIn,
    ConfigurationOut,
    ConfigurationVersionOut,
    Id,
    Settings,
    default_settings,
)

router = APIRouter(prefix="/configurations", tags=["configurations"])
ENTITY = "configuration"
DEFAULT_NAME = "Default"


def scope_of(row: dict[str, Any]) -> Literal["all", "departments", "checklists"]:
    if row["scope_checklist_ids"]:
        return "checklists"
    if row["scope_department_ids"]:
        return "departments"
    return "all"


def configuration_out(row: dict[str, Any]) -> ConfigurationOut:
    settings = Settings.model_validate(row["payload"])
    return ConfigurationOut(
        id=row["id"],
        name=row["name"],
        action_type=row["action_type"],
        description=row["description"],
        apply_mode=row["apply_mode"],
        scope=scope_of(row),
        scope_checklist_ids=list(row["scope_checklist_ids"]),
        scope_department_ids=list(row["scope_department_ids"]),
        is_default=row["is_default"],
        version=row["version"],
        status=STATUS_NAMES[row["status"]],
        settings=settings,
        priority_levels=len(settings.priority_choices),
        custom_field_count=len(settings.custom_fields),
        created_by_name=row["created_by_name"],
        updated_by_name=row["updated_by_name"],
        last_used_at=row["last_used_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """What the change log keeps: the settings a person chose, not the bookkeeping."""
    out = configuration_out(row).model_dump(mode="json", by_alias=True)
    for key in ("createdAt", "updatedAt", "lastUsedAt", "createdByName", "updatedByName"):
        out.pop(key)
    return out


PLAIN = "SELECT * FROM actions.configurations WHERE id = %s"
LOCKED = PLAIN + " FOR UPDATE"


async def _load(ctx: ActionsContext, configuration_id: str, *, lock: bool = False) -> dict:
    cid = path_id(configuration_id, "Configuration")
    await ctx.cur.execute(
        LOCKED if lock else PLAIN,
        (cid,),
    )
    row = await ctx.cur.fetchone()
    if row is None:
        raise ApiError(404, "not_found", "Configuration not found")
    return row


async def _name_free(ctx: ActionsContext, name: str, own_id: str | None = None) -> None:
    await ctx.cur.execute(
        "SELECT 1 FROM actions.configurations WHERE status = 1"
        " AND lower(btrim(name)) = lower(btrim(%s)) AND id IS DISTINCT FROM %s",
        (name, own_id),
    )
    if await ctx.cur.fetchone():
        raise ApiError(409, "name_taken", "Another active configuration has this name")


async def _add_version(cur: AsyncCursor, tenant_id: str, row: dict[str, Any]) -> None:
    await cur.execute(
        "INSERT INTO actions.configuration_versions (tenant_id, configuration_id, version, name,"
        " payload) VALUES (%s, %s, %s, %s, %s)",
        (tenant_id, row["id"], row["version"], row["name"], Jsonb(row["payload"])),
    )


def _columns(body: ConfigurationIn) -> dict[str, Any]:
    return {
        "name": body.name,
        "action_type": body.action_type,
        "description": body.description,
        "apply_mode": body.apply_mode,
        "scope_checklist_ids": body.scope_checklist_ids,
        "scope_department_ids": body.scope_department_ids,
        "payload": Jsonb(body.settings.model_dump(mode="json")),
    }


async def ensure_default(
    cur: AsyncCursor,
    tenant_id: str,
    *,
    user_id: str | None,
    user_name: str | None,
    request_id: str | None,
) -> dict[str, Any]:
    """The tenant's active default configuration, created once if missing (plan A6).

    Safe to call concurrently: the partial unique index lets only one insert win.
    """
    settings = default_settings().model_dump(mode="json")
    await cur.execute(
        "INSERT INTO actions.configurations (tenant_id, id, name, action_type, apply_mode,"
        " is_default, payload, created_by, created_by_name, updated_by, updated_by_name)"
        " VALUES (%s, %s, %s, 'Corrective', 'manual', true, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id) WHERE is_default AND status = 1 DO NOTHING RETURNING *",
        (
            tenant_id,
            new_id(),
            DEFAULT_NAME,
            Jsonb(settings),
            user_id,
            user_name,
            user_id,
            user_name,
        ),
    )
    made = await cur.fetchone()
    if made is not None:
        await _add_version(cur, tenant_id, made)
        await write_activity(
            cur,
            tenant_id=tenant_id,
            user_id=user_id,
            action="create_default",
            entity_type=ENTITY,
            entity_id=made["id"],
            before=None,
            after=snapshot(made),
            request_id=request_id,
            schema="actions",
            user_name=user_name,
        )
        return made
    await cur.execute(
        "SELECT * FROM actions.configurations WHERE is_default AND status = 1",
    )
    return await cur.fetchone()


@router.get("", response_model=Page[ConfigurationOut], summary="List action configurations")
async def list_configurations(
    ctx: Context,
    status: Literal["active", "archived"] = "active",
    search: Annotated[str, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ConfigurationOut]:
    ctx.require(SETTINGS_VIEW)
    params = PageParams(page=page, size=size)
    where = sql.SQL("status = {}").format(sql.Literal(STATUS_CODES[status]))
    if search.strip():
        pattern = sql.Literal(f"%{like(search.strip())}%")
        where = sql.SQL("{w} AND (name ILIKE {p} OR action_type ILIKE {p})").format(
            w=where, p=pattern
        )
    await ctx.cur.execute(
        sql.SQL("SELECT count(*) AS n FROM actions.configurations WHERE {}").format(where)
    )
    total = (await ctx.cur.fetchone())["n"]
    await ctx.cur.execute(
        sql.SQL(
            "SELECT * FROM actions.configurations WHERE {}"
            " ORDER BY is_default DESC, lower(name), id LIMIT {} OFFSET {}"
        ).format(where, sql.Literal(params.size), sql.Literal(params.offset))
        # No parameters: the search pattern is a literal whose `%` must not read as one.
    )
    rows = await ctx.cur.fetchall()
    return Page[ConfigurationOut].build([configuration_out(r) for r in rows], total, params)


@router.post(
    "", response_model=ConfigurationOut, status_code=201, summary="Add an action configuration"
)
async def create_configuration(ctx: Context, body: ConfigurationIn) -> ConfigurationOut:
    ctx.require(SETTINGS_CREATE)
    await _name_free(ctx, body.name)
    columns = _columns(body) | {
        "tenant_id": ctx.tenant_id,
        "id": new_id(),
        "created_by": ctx.user_id,
        "created_by_name": ctx.user_name,
        "updated_by": ctx.user_id,
        "updated_by_name": ctx.user_name,
    }
    await ctx.cur.execute(
        sql.SQL("INSERT INTO actions.configurations ({}) VALUES ({}) RETURNING *").format(
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        ),
        tuple(columns.values()),
    )
    row = await ctx.cur.fetchone()
    await _add_version(ctx.cur, ctx.tenant_id, row)
    await log(ctx, "create", ENTITY, row["id"], snapshot(row))
    return configuration_out(row)


@router.get(
    "/activity", response_model=Page[ActivityOut], summary="Change log of every configuration"
)
async def all_activity(
    ctx: Context,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ActivityOut]:
    ctx.require(SETTINGS_VIEW)
    return await activity_page(ctx, ENTITY, None, PageParams(page=page, size=size))


@router.post(
    "/ensure-default",
    response_model=ConfigurationOut,
    summary="The default configuration, created on first use",
)
async def ensure_default_configuration(ctx: Context) -> ConfigurationOut:
    ctx.require(SETTINGS_VIEW)
    row = await ensure_default(
        ctx.cur,
        ctx.tenant_id,
        user_id=ctx.user_id,
        user_name=ctx.user_name,
        request_id=ctx.request_id,
    )
    return configuration_out(row)


@router.get(
    "/match",
    response_model=ConfigurationOut | None,
    summary="The configuration that applies to a checklist (FR-006-04)",
)
async def match_configuration(
    ctx: Context,
    checklist_id: Annotated[Id | None, Query(alias="checklistId")] = None,
    department_ids: Annotated[list[Id], Query(alias="departmentIds", max_length=200)] = [],  # noqa: B006 (FastAPI copies query defaults)
) -> ConfigurationOut | None:
    if not (ctx.has(CREATE) or ctx.has(SETTINGS_VIEW)):
        raise ApiError(403, "forbidden", "Not allowed to raise actions or view their settings")
    row = await matching.applying_configuration(ctx.cur, checklist_id, department_ids)
    return configuration_out(row) if row else None


@router.get("/{configuration_id}", response_model=ConfigurationOut, summary="One configuration")
async def get_configuration(ctx: Context, configuration_id: str) -> ConfigurationOut:
    ctx.require(SETTINGS_VIEW)
    return configuration_out(await _load(ctx, configuration_id))


@router.put(
    "/{configuration_id}",
    response_model=ConfigurationOut,
    summary="Save a configuration as a new version",
)
async def update_configuration(
    ctx: Context, configuration_id: str, body: ConfigurationChange
) -> ConfigurationOut:
    ctx.require(SETTINGS_EDIT)
    before = await _load(ctx, configuration_id, lock=True)
    if before["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore this configuration before changing it")
    if before["version"] != body.version:
        raise ApiError(
            409,
            "version_conflict",
            "Someone else saved this configuration; reload it and try again",
            {"version": before["version"]},
        )
    await _name_free(ctx, body.name, before["id"])
    columns = _columns(body) | {
        "version": before["version"] + 1,
        "updated_by": ctx.user_id,
        "updated_by_name": ctx.user_name,
    }
    await ctx.cur.execute(
        sql.SQL(
            "UPDATE actions.configurations SET {}, updated_at = now() WHERE id = %s RETURNING *"
        ).format(
            sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder()) for c in columns
            )
        ),
        (*columns.values(), before["id"]),
    )
    after = await ctx.cur.fetchone()
    await _add_version(ctx.cur, ctx.tenant_id, after)
    await log(ctx, "update", ENTITY, after["id"], snapshot(after), snapshot(before))
    return configuration_out(after)


async def _set_status(ctx: ActionsContext, configuration_id: str, status: int) -> dict:
    before = await _load(ctx, configuration_id, lock=True)
    if before["status"] == status:
        raise ApiError(
            409, STATUS_NAMES[status], f"This configuration is already {STATUS_NAMES[status]}"
        )
    if status == ARCHIVED and before["is_default"]:
        raise ApiError(
            409,
            "default_cannot_archive",
            "The default configuration cannot be archived; make another one the default first",
        )
    if status == ACTIVE:
        await _name_free(ctx, before["name"], before["id"])
    await ctx.cur.execute(
        "UPDATE actions.configurations SET status = %s, updated_by = %s, updated_by_name = %s,"
        " updated_at = now() WHERE id = %s RETURNING *",
        (status, ctx.user_id, ctx.user_name, before["id"]),
    )
    after = await ctx.cur.fetchone()
    action = "archive" if status == ARCHIVED else "restore"
    await log(
        ctx,
        action,
        ENTITY,
        after["id"],
        {"status": STATUS_NAMES[status]},
        {"status": STATUS_NAMES[before["status"]]},
    )
    return after


@router.post("/{configuration_id}/archive", response_model=ConfigurationOut, summary="Archive")
async def archive_configuration(ctx: Context, configuration_id: str) -> ConfigurationOut:
    ctx.require(SETTINGS_ARCHIVE)
    return configuration_out(await _set_status(ctx, configuration_id, ARCHIVED))


@router.post("/{configuration_id}/restore", response_model=ConfigurationOut, summary="Restore")
async def restore_configuration(ctx: Context, configuration_id: str) -> ConfigurationOut:
    ctx.require(SETTINGS_ARCHIVE)
    return configuration_out(await _set_status(ctx, configuration_id, ACTIVE))


@router.post(
    "/{configuration_id}/make-default",
    response_model=ConfigurationOut,
    summary="Make this the default configuration",
)
async def make_default(ctx: Context, configuration_id: str) -> ConfigurationOut:
    ctx.require(SETTINGS_EDIT)
    target = await _load(ctx, configuration_id, lock=True)
    if target["status"] == ARCHIVED:
        raise ApiError(409, "archived", "Restore this configuration before making it the default")
    if target["is_default"]:
        return configuration_out(target)
    await ctx.cur.execute(
        "UPDATE actions.configurations SET is_default = false, updated_at = now()"
        " WHERE is_default AND status = 1 RETURNING id"
    )
    previous = [r["id"] for r in await ctx.cur.fetchall()]
    await ctx.cur.execute(
        "UPDATE actions.configurations SET is_default = true, updated_by = %s,"
        " updated_by_name = %s, updated_at = now() WHERE id = %s RETURNING *",
        (ctx.user_id, ctx.user_name, target["id"]),
    )
    after = await ctx.cur.fetchone()
    await log(
        ctx,
        "make_default",
        ENTITY,
        after["id"],
        {"isDefault": True},
        {"isDefault": False, "previousDefault": previous[0] if previous else None},
    )
    return configuration_out(after)


@router.get(
    "/{configuration_id}/versions/{version}",
    response_model=ConfigurationVersionOut,
    summary="A configuration as it was at one version",
)
async def get_version(ctx: Context, configuration_id: str, version: int) -> ConfigurationVersionOut:
    ctx.require(SETTINGS_VIEW)
    row = await _load(ctx, configuration_id)
    await ctx.cur.execute(
        "SELECT configuration_id, version, name, payload, created_at"
        " FROM actions.configuration_versions WHERE configuration_id = %s AND version = %s",
        (row["id"], version),
    )
    found = await ctx.cur.fetchone()
    if found is None:
        raise ApiError(404, "not_found", "Version not found")
    return ConfigurationVersionOut(
        configuration_id=found["configuration_id"],
        version=found["version"],
        name=found["name"],
        settings=Settings.model_validate(found["payload"]),
        created_at=found["created_at"],
    )


@router.get(
    "/{configuration_id}/activity",
    response_model=Page[ActivityOut],
    summary="Change log of one configuration",
)
async def configuration_activity(
    ctx: Context,
    configuration_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[ActivityOut]:
    ctx.require(SETTINGS_VIEW)
    row = await _load(ctx, configuration_id)
    return await activity_page(ctx, ENTITY, row["id"], PageParams(page=page, size=size))
