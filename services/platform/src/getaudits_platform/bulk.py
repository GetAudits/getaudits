"""The rules of a change to many records (feature 032; FR-032-02 to 05, 07).

Each record passes what a single edit checks (routes/locations.py, routes/users.py), using the same
functions. What many records share, such as one role or one tag, is looked up once and remembered.
Seats and reporting lines are followed through the whole change, so the third person moving to a
licence with two free seats is the one refused.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from getaudits_shared.errors import ApiError

from getaudits_platform.access import granting, require_location
from getaudits_platform.context import RequestContext
from getaudits_platform.repo import bulk as repo
from getaudits_platform.repo import locations as locations_repo
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.repo import users as users_repo
from getaudits_platform.routes.locations import FEATURE as LOCATIONS
from getaudits_platform.routes.users import check_role

EDIT = "location:portal:edit"
FIELDS = {
    "location": ("tags", "hierarchy_node_id", "time_zone"),
    "user": (
        "role_id",
        "licence_type",
        "reports_to_user_id",
        "responsible_location_ids",
        "tags",
    ),
}
_UNORDERED = ("tags", "responsible_location_ids")
CHANGED_SINCE = "Someone has changed this since"
NOT_FOUND = "Not found"

Values = dict[str, Any]


def same(field: str, a: Any, b: Any) -> bool:
    if field in _UNORDERED:
        return set(a or []) == set(b or [])
    return a == b


def values(kind: str, row: Values) -> Values:
    out = {f: row[f] for f in FIELDS[kind]}
    if kind == "user":
        out["responsible_location_ids"] = list(out["responsible_location_ids"] or [])
    out["tags"] = list(out["tags"] or [])
    return out


def _with(current: list[str], add: list[str], remove: list[str]) -> list[str]:
    kept = [v for v in current if v not in remove]
    return kept + [v for v in dict.fromkeys(add) if v not in kept]


def target(kind: str, row: Values, change: Values, tier: str | None) -> tuple[Values, Values]:
    """What the change makes of a record: the fields that differ, before and after. `tier` is the
    licence of the role being given."""
    now = values(kind, row)
    new = dict(now)
    new["tags"] = _with(now["tags"], change.get("add_tags", []), change.get("remove_tags", []))
    if kind == "user":
        new["responsible_location_ids"] = _with(
            now["responsible_location_ids"],
            change.get("add_locations", []),
            change.get("remove_locations", []),
        )
        if "role_id" in change:
            new["role_id"], new["licence_type"] = change["role_id"], tier
    for field in ("hierarchy_node_id", "time_zone", "reports_to_user_id"):
        if field in change:
            new[field] = change[field]
    differ = [f for f in now if not same(f, now[f], new[f])]
    return {f: now[f] for f in differ}, {f: new[f] for f in differ}


class Rules:
    """Checks one record after another. A record that passes counts for the ones after it."""

    def __init__(self, ctx: RequestContext) -> None:
        self.ctx = ctx
        self._seen: dict[tuple, ApiError | None] = {}
        self._managers: dict[str, str | None] | None = None
        self._limits: dict[str, int] | None = None
        self._used: dict[str, int] = {}
        self._sites: dict[str, str] | None = None

    async def _once(self, key: tuple, check: Callable[[], Awaitable[Any]]) -> None:
        if key not in self._seen:
            self._seen[key] = None
            try:
                await check()
            except ApiError as exc:
                self._seen[key] = exc
        error = self._seen[key]
        if error is not None:
            raise ApiError(error.status, error.code, error.message, error.details)

    async def tags(self, labels: list[str], had: list[str]) -> None:
        for label in labels:
            if label not in had:
                await self._once(
                    ("tag", label),
                    lambda label=label: tags_repo.check_labels(
                        self.ctx.cur, self.ctx.tenant_id, [label]
                    ),
                )

    async def node(self, node_id: str) -> None:
        async def check() -> None:
            if not await locations_repo.node_exists(self.ctx.cur, node_id):
                raise ApiError(422, "unknown_hierarchy_node", "Hierarchy node does not exist")

        await self._once(("node", node_id), check)

    async def role(self, role_id: str, tier: str) -> None:
        await self._once(("role", role_id, tier), lambda: check_role(self.ctx, role_id, tier))

    async def sites(self, ids: list[str]) -> None:
        if self._sites is None:
            self._sites = await users_repo.location_companies(self.ctx.cur)
        if any(i not in self._sites for i in ids):
            raise ApiError(422, "invalid_location", "Choose active locations")

    async def manager(self, user_id: str | None, manager_id: str) -> None:
        """The rule of a single edit: another existing person, and no reporting loop."""
        if self._managers is None:
            self._managers = await repo.managers(self.ctx.cur)
        if manager_id == user_id or manager_id not in self._managers:
            raise ApiError(422, "invalid_reports_to", "Reports to must be another user")
        seen: set[str] = set()
        up: str | None = manager_id
        while up is not None and up not in seen:
            if up == user_id:
                raise ApiError(422, "invalid_reports_to", "This would make a reporting loop")
            seen.add(up)
            up = self._managers.get(up)

    async def seat(self, tier: str) -> None:
        if self._limits is None:
            self._limits = await users_repo.seat_limits(self.ctx.cur)
            self._used = await users_repo.seats_used(self.ctx.cur)
        if tier in self._limits and self._used.get(tier, 0) + 1 > self._limits[tier]:
            raise ApiError(409, "no_seats", f"No {tier.title()} licence seats are available")

    async def record(self, kind: str, row: Values, new: Values) -> None:
        """Raise when this record may not get these values."""
        if row["status"] == 2:
            raise ApiError(409, "archived", "Archived")
        await self.tags(new.get("tags", []), row["tags"] or [])
        if kind == "location":
            require_location(self.ctx.access, LOCATIONS, EDIT, row["company_id"], row["id"])
            if new.get("hierarchy_node_id"):
                await self.node(new["hierarchy_node_id"])
        else:
            await self._person(row, new)

    async def _person(self, row: Values, new: Values) -> None:
        tier = new.get("licence_type", row["licence_type"])
        moves = tier != row["licence_type"]
        if "role_id" in new or moves:
            if row["is_owner"]:
                raise ApiError(
                    403, "owner_locked", "The Owner's role and licence cannot be changed"
                )
            role_id = new.get("role_id", row["role_id"])
            if role_id is None:
                raise ApiError(422, "invalid_role", "Had no role before")
            await self.role(role_id, tier)
            if moves:
                await self.seat(tier)
        if new.get("reports_to_user_id"):
            await self.manager(row["id"], new["reports_to_user_id"])
        had = row["responsible_location_ids"] or []
        await self.sites([i for i in new.get("responsible_location_ids", []) if i not in had])
        # Everything passed: later records are checked against this one as changed.
        if moves:
            self._used[tier] = self._used.get(tier, 0) + 1
            self._used[row["licence_type"]] = self._used.get(row["licence_type"], 1) - 1
        if "reports_to_user_id" in new and self._managers is not None:
            self._managers[row["id"]] = new["reports_to_user_id"]


def may_see(ctx: RequestContext, kind: str, row: Values) -> bool:
    if kind == "user":
        return True
    return any(
        c.covers_location(row["company_id"], row["id"])
        for c in granting(ctx.access, LOCATIONS, "location:portal:view")
    )
