"""Database access. The tenant is set with SET LOCAL inside each transaction, never per session.

Prepared statements are off (prepare_threshold=None) so connections stay poolable behind RDS
Proxy. Neither the set_config function nor a plain SET is used anywhere (plan risk R5).
"""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg import AsyncCursor, sql
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from getaudits_shared.ids import normalize_id
from getaudits_shared.settings import BaseServiceSettings

_HEX32 = re.compile(r"[0-9a-f]{32}")


def validate_tenant_id(value: str) -> str:
    """Return the 32 hex form of a tenant id (32 hex or a dashed UUID) or raise ValueError."""
    tenant_id = normalize_id(value)
    if not _HEX32.fullmatch(tenant_id):  # defence in depth: the value goes into a SQL literal
        raise ValueError("not a valid id")
    return tenant_id


def make_pool(
    settings: BaseServiceSettings | None = None,
    *,
    conninfo: str | None = None,
    min_size: int = 1,
    max_size: int = 4,
) -> AsyncConnectionPool:
    """Create a closed pool; the caller opens it (await pool.open()) and closes it."""
    url = conninfo or (settings.database_url if settings else None)
    if not url:
        raise ValueError("a database url is required")
    return AsyncConnectionPool(
        url,
        min_size=min_size,
        max_size=max_size,
        open=False,
        kwargs={"prepare_threshold": None, "row_factory": dict_row},
    )


@asynccontextmanager
async def tenant_transaction(
    pool: AsyncConnectionPool, tenant_id: str
) -> AsyncIterator[AsyncCursor]:
    """BEGIN, SET LOCAL app.tenant_id, yield a cursor, then commit (or roll back on error)."""
    validated = validate_tenant_id(tenant_id)
    async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
        await cur.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(validated)))
        yield cur
