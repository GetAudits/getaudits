import pytest
from getaudits_shared.activity import write_activity
from getaudits_shared.db import make_pool, tenant_transaction
from getaudits_shared.ids import new_id

pytestmark = pytest.mark.anyio


async def test_write_activity_inside_a_tenant_transaction(migrated_db, tenants):
    tenant, entity = tenants[0], new_id()
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=1)
    await pool.open()
    try:
        async with tenant_transaction(pool, tenant) as cur:
            activity_id = await write_activity(
                cur,
                tenant_id=tenant,
                user_id=new_id(),
                action="create",
                entity_type="company",
                entity_id=entity,
                before=None,
                after={"name": "Acme"},
                request_id="req-1",
            )
        async with tenant_transaction(pool, tenant) as cur:
            await cur.execute(
                "SELECT action, before, after, request_id, at FROM platform.activity_log"
                " WHERE id = %s",
                (activity_id,),
            )
            row = await cur.fetchone()
    finally:
        await pool.close()
    assert row["action"] == "create"
    assert row["before"] is None
    assert row["after"] == {"name": "Acme"}
    assert row["request_id"] == "req-1"
    assert row["at"].utcoffset().total_seconds() == 0
