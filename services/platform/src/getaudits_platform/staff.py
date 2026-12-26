"""Who counts as GetAudits' own staff, and what each role may do (feature 027; FR-027-05 to 07).

Staff are people of one tenant, GetAudits' own, named by its code in `GETAUDITS_STAFF_TENANT`. Its
Owner is the first product owner; everyone else is added on the Staff page. With the setting empty
there are no staff and every staff route answers 404, as if it were not there.

Lists that span customers come from the `platform.staff_*` functions, which check the caller again
in the database. Work on one customer runs in `customer_transaction`: an ordinary transaction for
that tenant, under the same row-level security and activity log as the customer's own requests.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from getaudits_shared.auth import Claims
from getaudits_shared.db import tenant_transaction
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor

from getaudits_platform import second_step
from getaudits_platform.context import RequestContext, request_context

FEATURE = "feat:staff"
VIEW = "staff:portal:view"
HELP = "staff:help:edit"
ANNOUNCE = "staff:announcement:edit"
PLANS = "staff:plan:edit"
TEAM = "staff:team:edit"

# Minutes without activity before staff are signed out; Governance can only make it shorter.
IDLE_MINUTES = 30

ROLES: dict[str, tuple[str, ...]] = {
    "support": (VIEW, HELP),
    "support_lead": (VIEW, HELP, ANNOUNCE),
    "product_owner": (VIEW, HELP, ANNOUNCE, PLANS, TEAM),
}


@dataclass
class StaffContext:
    ctx: RequestContext
    role: str

    @property
    def cur(self) -> AsyncCursor:
        return self.ctx.cur

    @property
    def user_id(self) -> str:
        return self.ctx.user["id"]

    def need(self, action: str) -> None:
        if action not in ROLES[self.role]:
            raise ApiError(403, "forbidden", "Your staff role does not allow this")


async def staff_role(cur: AsyncCursor, code: str, user: dict[str, Any], home: str) -> str | None:
    """The person's staff role, or None. `home` is the code of GetAudits' own tenant."""
    if not home or code.upper() != home.upper():
        return None
    await cur.execute(
        "SELECT role, status FROM platform.staff_members WHERE user_id = %s", (user["id"],)
    )
    row = await cur.fetchone()
    if row is not None:
        return row["role"] if row["status"] == 1 else None
    if not user["is_owner"]:
        return None
    await cur.execute(
        "INSERT INTO platform.staff_members (tenant_id, user_id, role)"
        " SELECT id, %s, 'product_owner' FROM platform.tenants ON CONFLICT DO NOTHING",
        (user["id"],),
    )
    # Read again: someone may have been given another role at the same moment.
    await cur.execute(
        "SELECT role, status FROM platform.staff_members WHERE user_id = %s", (user["id"],)
    )
    row = await cur.fetchone()
    return row["role"] if row is not None and row["status"] == 1 else None


def staff_policies(role: str) -> dict[str, Any]:
    """`/me`'s entry for the staff pages. The menu reads it; the routes check the role itself."""
    scope = {"hierarchy_paths": [], "tags": [], "exact_entity_ids": [], "departments": []}
    return {FEATURE: {"action_scopes": {action: dict(scope) for action in ROLES[role]}}}


@asynccontextmanager
async def staff_context(
    request: Request, claims: Claims, action: str
) -> AsyncIterator[StaffContext]:
    async with request_context(request, claims) as ctx:
        await ctx.cur.execute("SELECT code FROM platform.tenants")
        tenant = await ctx.cur.fetchone()
        role = await staff_role(
            ctx.cur, tenant["code"], ctx.user, request.app.state.staff_tenant or ""
        )
        if role is None:
            raise ApiError(404, "not_found", "Not found")
        # `request_context` asks this of everyone already on the staff list; the first product
        # owner joins it only here.
        second_step.refuse_if_needed({**ctx.user, "is_staff": True})
        staff = StaffContext(ctx=ctx, role=role)
        staff.need(action)
        yield staff


@asynccontextmanager
async def customer_transaction(
    request: Request, staff: StaffContext, customer_id: str
) -> AsyncIterator[tuple[AsyncCursor, dict[str, Any]]]:
    """A transaction for one customer, and that customer's tenant row. The caller has already been
    checked as staff by `staff_context`.

    A route that changes something calls `log_staff` before this block ends, so a change is never
    saved when its line in the staff log could not be written. What the route answers with is read
    in a new `staff_context`: a failed read must not take the log line back."""
    if customer_id == staff.ctx.tenant_id:
        raise ApiError(404, "not_found", "No such customer")
    async with tenant_transaction(request.app.state.pool, customer_id) as cur:
        await cur.execute("SELECT id, name, code, created_at FROM platform.tenants")
        tenant = await cur.fetchone()
        if tenant is None:
            raise ApiError(404, "not_found", "No such customer")
        yield cur, tenant


async def log_staff(
    staff: StaffContext, action: str, customer: dict[str, Any] | None = None, detail: str = ""
) -> None:
    """One line in the staff log. It is written once and never changed (Article 5)."""
    await staff.cur.execute(
        "INSERT INTO platform.staff_log (id, tenant_id, user_id, action, customer_id,"
        " customer_name, detail) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            new_id(),
            staff.ctx.tenant_id,
            staff.user_id,
            action,
            customer["id"] if customer else None,
            customer["name"] if customer else None,
            detail,
        ),
    )
