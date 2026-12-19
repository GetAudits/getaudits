"""Daily extension (004 plan module `extend.py`; BR-004-01).

Run once a day per tenant inside that tenant's transaction: every active schedule whose horizon
is short of 90 days ahead gets occurrences up to the new horizon. The insert is idempotent, so a
repeated or overlapping run adds nothing. Row-level security means the job sees one tenant at a
time; which tenants to visit is decided where the job is wired up (004 T15).
"""

from datetime import datetime

from getaudits_shared.db import tenant_transaction
from psycopg import AsyncCursor
from psycopg_pool import AsyncConnectionPool

from getaudits_schedules import generate
from getaudits_schedules.repo import schedules as repo


async def extend(cur: AsyncCursor, now: datetime) -> int:
    """Extend this tenant's schedules; the number whose horizon moved."""
    until = generate.horizon(now)
    await cur.execute(
        f"SELECT s.tenant_id, {repo.COLUMNS} FROM schedules.schedules s"  # noqa: S608  (fixed columns)
        " WHERE s.status = %s AND s.horizon_until < %s ORDER BY s.id FOR UPDATE",
        (repo.ACTIVE, until),
    )
    rows = await cur.fetchall()
    for row in rows:
        occurrences = generate.plan(generate.series_of(row), now, until=until)
        await generate.insert(
            cur,
            tenant_id=row["tenant_id"],
            schedule_id=row["id"],
            company_name=row["company_name"],
            mode=row["assignee_mode"],
            locked=row["lock_default"],
            occurrences=occurrences,
        )
        await repo.update(cur, row["id"], {"horizon_until": until})
    return len(rows)


async def run(pool: AsyncConnectionPool, tenant_ids: list[str], now: datetime) -> dict[str, int]:
    """The job entry: one transaction per tenant, so one tenant's failure leaves others done."""
    done: dict[str, int] = {}
    for tenant_id in tenant_ids:
        async with tenant_transaction(pool, tenant_id) as cur:
            done[tenant_id] = await extend(cur, now)
    return done
