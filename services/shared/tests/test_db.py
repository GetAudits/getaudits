import pytest
from getaudits_shared.db import make_pool, tenant_transaction, validate_tenant_id
from psycopg.errors import UndefinedObject

pytestmark = pytest.mark.anyio

HEX = "0123456789abcdef0123456789abcdef"
UUID = "01234567-89ab-cdef-0123-456789abcdef"


@pytest.fixture
async def pool(pg_url):
    p = make_pool(conninfo=pg_url, min_size=1, max_size=1)
    await p.open()
    yield p
    await p.close()


def test_validate_accepts_hex_and_uuid():
    assert validate_tenant_id(HEX) == HEX
    assert validate_tenant_id(UUID) == HEX


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "x",
        "1'; DROP TABLE tenants; --",
        HEX + "'",
        "'" + HEX,
        HEX[:-1],
        HEX + "0",
        "0123456789abcdef0123456789abcde\n",
    ],
)
def test_validate_rejects_injection_and_junk(bad):
    with pytest.raises(ValueError, match="valid id"):
        validate_tenant_id(bad)


async def test_tenant_is_set_inside_the_transaction(pool):
    async with tenant_transaction(pool, HEX) as cur:
        await cur.execute("SELECT current_setting('app.tenant_id', true) AS t")
        assert (await cur.fetchone())["t"] == HEX


async def test_set_local_value_is_gone_after_commit(pool):
    async with tenant_transaction(pool, HEX):
        pass
    # max_size=1, so this is the same connection that carried the transaction.
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT current_setting('app.tenant_id', true) AS t")
        assert (await cur.fetchone())["t"] in (None, "")


async def test_set_local_value_is_gone_after_rollback(pool):
    with pytest.raises(RuntimeError):
        async with tenant_transaction(pool, HEX):
            raise RuntimeError("boom")
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT current_setting('app.tenant_id', true) AS t")
        assert (await cur.fetchone())["t"] in (None, "")


async def test_invalid_tenant_never_reaches_the_database(pool):
    with pytest.raises(ValueError, match="valid id"):
        async with tenant_transaction(pool, "x'; SELECT 1; --"):
            pytest.fail("must not run")


async def test_dashed_uuid_is_stored_in_hex_form(pool):
    async with tenant_transaction(pool, UUID) as cur:
        await cur.execute("SELECT current_setting('app.tenant_id') AS t")
        assert (await cur.fetchone())["t"] == HEX


async def test_no_prepared_statements(pool):
    async with tenant_transaction(pool, HEX) as cur:
        for _ in range(8):  # more than the default prepare threshold
            await cur.execute("SELECT 1 AS one")
        await cur.execute("SELECT count(*) AS n FROM pg_prepared_statements")
        assert (await cur.fetchone())["n"] == 0


async def test_unset_setting_is_not_an_error_with_missing_ok(pool):
    async with pool.connection() as conn:
        with pytest.raises(UndefinedObject):
            await conn.execute("SELECT current_setting('app.never_set')")
