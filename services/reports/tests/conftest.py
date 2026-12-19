"""Fixtures: a fresh migrated database per session and connections as each role (006 T18)."""

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from getaudits_shared.testing import fixtures as shared_fixtures
from psycopg import sql
from sqlalchemy.engine import make_url

anyio_backend = shared_fixtures.anyio_backend
fake_issuer = shared_fixtures.fake_issuer
pg_url = shared_fixtures.pg_url

REPORTS_DIR = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
APP_PASSWORD = "reports-app-local-test"  # throwaway, local test cluster only


def with_database(url: str, dbname: str, user: str | None = None, password: str | None = None):
    parsed = make_url(url).set(database=dbname)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    cfg = Config(str(REPORTS_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPORTS_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


class TestDatabase:
    __test__ = False

    def __init__(self, admin_url: str, name: str) -> None:
        self.name = name
        self.admin_url = with_database(admin_url, name)
        self.app_url = with_database(admin_url, name, "reports_app", APP_PASSWORD)

    def admin(self) -> psycopg.Connection:
        return psycopg.connect(self.admin_url, autocommit=True)

    def app(self) -> psycopg.Connection:
        return psycopg.connect(self.app_url)


def create_database(admin_url: str) -> TestDatabase:
    name = f"ga_test_{uuid.uuid4().hex[:12]}"
    assert re.fullmatch(r"ga_test_[0-9a-f]{12}", name)
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return TestDatabase(admin_url, name)


def drop_database(admin_url: str, db: TestDatabase) -> None:
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db.name))
        )


def set_app_password(admin_url: str) -> None:
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(
            sql.SQL("ALTER ROLE reports_app PASSWORD {}").format(sql.Literal(APP_PASSWORD))
        )


@pytest.fixture(scope="session")
def migrated_db(pg_url):
    db = create_database(pg_url)
    command.upgrade(alembic_config(db.admin_url), "head")
    set_app_password(pg_url)
    yield db
    drop_database(pg_url, db)


@pytest.fixture
def empty_db(pg_url):
    db = create_database(pg_url)
    yield db
    drop_database(pg_url, db)


@pytest.fixture
def make_alembic_config():
    return alembic_config


class Api:
    """A TestClient for the reports app as `reports_app`, with an access-grant helper."""

    def __init__(self, client, issuer, signer) -> None:
        self.client = client
        self.issuer = issuer
        self.signer = signer

    def as_user(
        self,
        tenant_id: str,
        actions=("report:portal:view",),
        *,
        entity_ids: list[str] | None = None,
        location_ids: list[str] | None = None,
        checklist_ids: list[str] | None = None,
        departments: list[str] | None = None,
        tags: list[str] | None = None,
        name: str = "Ada Lovelace",
    ) -> dict:
        from getaudits_shared.access_grant import GrantCapsule, GrantClaims, issue_grant

        uid = "1" * 32
        sub = f"sub-{uid[:8]}"
        grant = issue_grant(
            self.signer,
            GrantClaims(
                sub=sub,
                tenant_id=tenant_id,
                user_id=uid,
                user_name=name,
                licence="FULL",
                service="reports",
                capsules=[
                    GrantCapsule(
                        policy_id="p" * 32,
                        grants={"feat:reports": list(actions)} if actions else {},
                        entity_ids=entity_ids or [],
                        location_ids=location_ids or [],
                        checklist_ids=checklist_ids or [],
                        department_ids=departments or [],
                        checklist_tag_ids=tags or [],
                    )
                ],
            ),
        )
        return {
            "Authorization": f"Bearer {self.issuer.mint(sub, tenant_id)}",
            "X-Access-Grant": grant,
        }


class FakeInternal:
    """An internal function for tests (plan A3): answers registered per tenant and op key, as the
    real operations answer; `down` makes every call fail like an unreachable function."""

    def __init__(self, key: str) -> None:
        self.key = key
        self.answers: dict[tuple[str, str], dict] = {}
        self.refusals: dict[tuple[str, str], str] = {}
        self.calls: list[str] = []
        self.down = False

    async def call(self, op: str, tenant_id: str, **args):
        from getaudits_shared.internal import InternalCallError, InternalRefusal

        self.calls.append(op)
        if self.down:
            raise InternalCallError("down")
        found = (tenant_id, args[self.key])
        if found in self.refusals:
            raise InternalRefusal(self.refusals[found], "refused")
        if found not in self.answers:
            raise InternalRefusal("not_found", "No such thing.")
        return self.answers[found]


AUDITS = FakeInternal("audit_id")
PLATFORM = FakeInternal("location_id")
LINK_KEY = b"report-link-test-key"


@pytest.fixture
def internal():
    AUDITS.down = PLATFORM.down = False
    return AUDITS, PLATFORM


@pytest.fixture(scope="session")
def blobs(tmp_path_factory):
    """The report store the API and the test reporter share (a local folder)."""
    from getaudits_shared.blobs import LocalBlobStore

    return LocalBlobStore(
        tmp_path_factory.mktemp("report-files"), b"reports-test-secret", prefix="/api/reports"
    )


@pytest.fixture
def reporter(blobs, internal):
    """The consumer's report maker with the fakes, uncompressed so tests can read the PDF."""
    from getaudits_reports.make import Reporter

    return Reporter(
        audits=AUDITS,
        platform=PLATFORM,
        store=blobs,
        link_key=LINK_KEY,
        fetch=lambda url: None,
        compress=False,
    )


@pytest.fixture(scope="session")
def api(migrated_db, fake_issuer, blobs):
    import asyncio

    from fastapi.testclient import TestClient
    from getaudits_reports.app import create_app
    from getaudits_shared.access_grant import GrantVerifier, LocalSigner, jwks_of
    from getaudits_shared.auth import TokenVerifier
    from getaudits_shared.db import make_pool

    verifier = TokenVerifier(
        fake_issuer.issuer,
        fake_issuer.client_id,
        fake_issuer.jwks_url,
        jwks_fetcher=fake_issuer.jwks,
    )
    signer = LocalSigner.generate()
    grants = GrantVerifier("reports", jwks_fetcher=lambda: jwks_of(signer))
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    app = create_app(
        token_verifier=verifier,
        grant_verifier=grants,
        pool=pool,
        clock=lambda: NOW,
        audits=AUDITS,
        platform=PLATFORM,
        blob_store=blobs,
        link_key=LINK_KEY,
    )
    with TestClient(
        app,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
        raise_server_exceptions=False,
    ) as client:
        yield Api(client, fake_issuer, signer)


@pytest.fixture
def db_rows(migrated_db):
    """Run a query as the app role inside one tenant and return dict rows."""
    from psycopg.rows import dict_row

    def run(tenant_id: str, query: str, params: tuple = ()) -> list[dict]:
        with migrated_db.app() as conn, conn.transaction():
            conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)))
            cur = conn.cursor(row_factory=dict_row)
            cur.execute(query, params)
            return cur.fetchall() if cur.description else []

    return run


@pytest.fixture
def in_tenant(migrated_db):
    """Run `await fn(cur)` inside one tenant transaction as the app role, as the consumer
    would, and return its result."""
    import asyncio

    from getaudits_shared.db import make_pool, tenant_transaction

    def run(tenant_id: str, fn):
        async def main():
            pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=1)
            await pool.open()
            try:
                async with tenant_transaction(pool, tenant_id) as cur:
                    return await fn(cur)
            finally:
                await pool.close()

        return asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)

    return run


@pytest.fixture
def tenant() -> str:
    """A fresh tenant id per test: row-level security keeps tests apart."""
    return uuid.uuid4().hex
