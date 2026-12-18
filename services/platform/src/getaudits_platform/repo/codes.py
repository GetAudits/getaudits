"""Per-tenant codes such as `<tenant code>-CO-00001` (plan A8)."""

from psycopg import AsyncCursor

ALLOCATE = (
    "INSERT INTO platform.code_counters (tenant_id, kind, next_value) VALUES (%s, %s, 2)"
    " ON CONFLICT (tenant_id, kind) DO UPDATE"
    " SET next_value = platform.code_counters.next_value + 1, updated_at = now()"
    " RETURNING next_value - 1 AS value"
)
PREFIX = {"company": "CO", "location": "LOC"}


async def next_code(cur: AsyncCursor, tenant_id: str, kind: str, table: str) -> str:
    """Allocate the next free code; the counter row lock serialises concurrent requests."""
    await cur.execute("SELECT code FROM platform.tenants")
    tenant_code = (await cur.fetchone())["code"]
    for _ in range(1000):
        await cur.execute(ALLOCATE, (tenant_id, kind))
        value = (await cur.fetchone())["value"]
        code = f"{tenant_code}-{PREFIX[kind]}-{value:05d}"
        await cur.execute(f"SELECT 1 FROM platform.{table} WHERE code = %s", (code,))  # noqa: S608  (table is a fixed name from the caller)
        if await cur.fetchone() is None:
            return code
    raise RuntimeError("no free code found")
