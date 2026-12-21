"""Configuration health (009 T12; FR-009-17; US-009-06; plan A9).

Five checks, each asking the service that owns the data through its internal function:

- locations with no assignee rule: platform `locations` (active), then actions `assignee_gaps`;
- checklists with failing choices but no action configuration: forms `published_checklists`,
  then actions `configuration_gaps`;
- published checklists not scheduled anywhere: forms, then schedules `unscheduled`;
- schedules with no assignees: schedules `unassigned`;
- users with no role: platform `users_without_role`.

Webhooks failing for 24 hours joins when webhooks exist (009 T25). A run stores each check's
result in `analytics.health_results` (status, how many gaps, the first 50 with a link to fix
each, when and by whom) and writes the activity log. A service that cannot be reached marks
only its checks "unavailable". Results come from the last run; a check never run reads
"not_run". Both routes need full analytics access.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.errors import ApiError
from psycopg.types.json import Jsonb

from getaudits_analytics.access import FULL, AnalyticsContext, Context
from getaudits_analytics.internal import InternalRefusal, call
from getaudits_analytics.routes.common import Camel

router = APIRouter(tags=["configuration health"])

MAX_ITEMS = 50
# The most ids an internal operation takes or returns at once, and the most pages read per check.
CHUNK = 5000
MAX_PAGES = 100


class Gap(Camel):
    id: str
    name: str
    fix_path: str


class CheckResult(Camel):
    key: str
    title: str
    status: str
    found: int
    items: list[Gap]
    message: str | None
    ran_at: datetime | None
    ran_by: str | None


class HealthOut(Camel):
    checks: list[CheckResult]
    ran_at: datetime | None


class CheckUnavailableError(Exception):
    """A check could not finish; its message is shown to the reader."""


Found = list[Gap]
Check = Callable[[AnalyticsContext, Request, "Cache"], Awaitable[Found]]


class Cache:
    """Reads shared by several checks in one run (published checklists)."""

    def __init__(self) -> None:
        self.checklists: list[dict[str, Any]] | None = None


async def _ask(transport: Any, service: str, op: str, tenant: str, **args: Any) -> Any:
    try:
        return await call(transport, service, op, tenant, **args)
    except ApiError as exc:
        raise CheckUnavailableError(f"The {service} service cannot be reached.") from exc
    except InternalRefusal as exc:
        raise CheckUnavailableError(f"The {service} service refused the check.") from exc


async def _all_pages(
    transport: Any, service: str, op: str, tenant: str, key: str, **args: Any
) -> list[dict[str, Any]]:
    """Every item of a paged internal operation (`after`, `next`). A check never reports on part
    of the data: past MAX_PAGES pages it says it could not run (CodeAnt on #412)."""
    items: list[dict[str, Any]] = []
    after = None
    for _ in range(MAX_PAGES):
        page = await _ask(
            transport, service, op, tenant, **args, **({"after": after} if after else {})
        )
        items.extend(page.get(key, []))
        after = page.get("next")
        if not after:
            return items
    raise CheckUnavailableError(f"There are too many records in {service} to check at once.")


async def _in_chunks(
    transport: Any, service: str, op: str, tenant: str, arg: str, values: list[Any], key: str
) -> list[str]:
    """Ask in chunks of CHUNK, the most an internal operation takes at once (CodeAnt on #412)."""
    found: list[str] = []
    for start in range(0, len(values), CHUNK):
        result = await _ask(transport, service, op, tenant, **{arg: values[start : start + CHUNK]})
        found.extend(result.get(key, []))
    return found


async def _checklists(ctx: AnalyticsContext, request: Request, cache: Cache) -> list[dict]:
    if cache.checklists is None:
        cache.checklists = await _all_pages(
            request.app.state.forms, "forms", "published_checklists", ctx.tenant_id, "checklists"
        )
    return cache.checklists


async def _locations(ctx: AnalyticsContext, request: Request, cache: Cache) -> Found:
    rows = await _all_pages(
        request.app.state.platform,
        "platform",
        "locations",
        ctx.tenant_id,
        "locations",
        status="active",
        limit=CHUNK,
    )
    names = {loc["id"]: loc["name"] for loc in rows}
    gaps = await _in_chunks(
        request.app.state.actions,
        "actions",
        "assignee_gaps",
        ctx.tenant_id,
        "location_ids",
        sorted(names),
        "locationIds",
    )
    hits = sorted((i for i in set(gaps) if i in names), key=lambda i: (names[i].lower(), i))
    return [Gap(id=i, name=names[i], fix_path="/actions/assignees") for i in hits]


def _by_name(checklists: list[dict[str, Any]], wanted: set[str], fix: str) -> Found:
    hits = [c for c in checklists if c["id"] in wanted]
    hits.sort(key=lambda c: (str(c["name"]).lower(), c["id"]))
    return [Gap(id=c["id"], name=c["name"], fix_path=fix) for c in hits]


async def _unconfigured(ctx: AnalyticsContext, request: Request, cache: Cache) -> Found:
    failing = [c for c in await _checklists(ctx, request, cache) if c.get("failingChoices")]
    wanted = await _in_chunks(
        request.app.state.actions,
        "actions",
        "configuration_gaps",
        ctx.tenant_id,
        "checklists",
        [{"id": c["id"], "departmentIds": c["departmentIds"]} for c in failing],
        "checklistIds",
    )
    return _by_name(failing, set(wanted), "/actions/settings")


async def _unscheduled(ctx: AnalyticsContext, request: Request, cache: Cache) -> Found:
    checklists = await _checklists(ctx, request, cache)
    wanted = await _in_chunks(
        request.app.state.schedules,
        "schedules",
        "unscheduled",
        ctx.tenant_id,
        "checklist_ids",
        [c["id"] for c in checklists],
        "checklistIds",
    )
    return _by_name(checklists, set(wanted), "/schedules/new")


async def _unassigned(ctx: AnalyticsContext, request: Request, cache: Cache) -> Found:
    result = await _ask(request.app.state.schedules, "schedules", "unassigned", ctx.tenant_id)
    return [
        Gap(id=s["id"], name=s["title"], fix_path=f"/schedules/{s['id']}/edit")
        for s in result.get("schedules", [])
    ]


async def _roleless(ctx: AnalyticsContext, request: Request, cache: Cache) -> Found:
    result = await _ask(request.app.state.platform, "platform", "users_without_role", ctx.tenant_id)
    return [
        Gap(id=u["id"], name=u["name"], fix_path="/configuration/users")
        for u in result.get("users", [])
    ]


CHECKS: list[tuple[str, str, Check]] = [
    ("locations_without_assignee", "Locations with no assignee rule", _locations),
    (
        "checklists_without_configuration",
        "Checklists with failing choices but no action configuration",
        _unconfigured,
    ),
    ("checklists_not_scheduled", "Published checklists not scheduled anywhere", _unscheduled),
    ("schedules_without_assignees", "Schedules with no assignees", _unassigned),
    ("users_without_role", "Users with no role", _roleless),
]
TITLES = {key: title for key, title, _ in CHECKS}


async def _read(ctx: AnalyticsContext) -> HealthOut:
    await ctx.cur.execute(
        "SELECT check_key, status, found, items, message, ran_at, ran_by_name"
        " FROM analytics.health_results"
    )
    stored = {r["check_key"]: r for r in await ctx.cur.fetchall()}
    checks = []
    for key, title, _ in CHECKS:
        row = stored.get(key)
        if row is None:
            checks.append(
                CheckResult(
                    key=key,
                    title=title,
                    status="not_run",
                    found=0,
                    items=[],
                    message=None,
                    ran_at=None,
                    ran_by=None,
                )
            )
            continue
        checks.append(
            CheckResult(
                key=key,
                title=title,
                status=row["status"],
                found=row["found"],
                items=[Gap(**item) for item in row["items"]],
                message=row["message"],
                ran_at=row["ran_at"],
                ran_by=row["ran_by_name"],
            )
        )
    times = [c.ran_at for c in checks if c.ran_at is not None]
    return HealthOut(checks=checks, ran_at=max(times) if times else None)


@router.get(
    "/configuration-health",
    response_model=HealthOut,
    response_model_by_alias=True,
    summary="The last configuration health results (FR-009-17; full access)",
)
async def get_health(ctx: Context) -> HealthOut:
    ctx.require(FULL)
    return await _read(ctx)


@router.post(
    "/configuration-health/run",
    response_model=HealthOut,
    response_model_by_alias=True,
    summary="Run every configuration health check now (FR-009-17; full access)",
)
async def run_health(ctx: Context, request: Request) -> HealthOut:
    ctx.require(FULL)
    cache = Cache()
    summary: dict[str, Any] = {}
    for key, _, check in CHECKS:
        message = None
        try:
            found = await check(ctx, request, cache)
            status = "attention" if found else "ok"
        except CheckUnavailableError as exc:
            found, status, message = [], "unavailable", str(exc)
        items = [g.model_dump(by_alias=False) for g in found[:MAX_ITEMS]]
        await ctx.cur.execute(
            "INSERT INTO analytics.health_results (tenant_id, check_key, status, found, items,"
            " message, ran_at, ran_by, ran_by_name) VALUES (%(t)s, %(k)s, %(s)s, %(n)s, %(i)s,"
            " %(m)s, %(at)s, %(u)s, %(un)s) ON CONFLICT (tenant_id, check_key) DO UPDATE SET"
            " status = excluded.status, found = excluded.found, items = excluded.items,"
            " message = excluded.message, ran_at = excluded.ran_at, ran_by = excluded.ran_by,"
            " ran_by_name = excluded.ran_by_name",
            {
                "t": ctx.tenant_id,
                "k": key,
                "s": status,
                "n": len(found),
                "i": Jsonb(items),
                "m": message,
                "at": ctx.now,
                "u": ctx.user_id,
                "un": (ctx.grant.user_name or "")[:200] or None,
            },
        )
        summary[key] = {"status": status, "found": len(found)}
    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user_id,
        user_name=ctx.grant.user_name or "",
        action="run",
        entity_type="configuration_health",
        entity_id=ctx.tenant_id,
        before=None,
        after=summary,
        request_id=ctx.request_id,
        schema="analytics",
    )
    return await _read(ctx)
