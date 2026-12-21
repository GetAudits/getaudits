"""Fixtures: a fresh migrated database per session and connections as each role (010 T1)."""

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

COPILOT_DIR = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
APP_PASSWORD = "copilot-app-local-test"  # throwaway, local test cluster only


def with_database(url: str, dbname: str, user: str | None = None, password: str | None = None):
    parsed = make_url(url).set(database=dbname)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    cfg = Config(str(COPILOT_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(COPILOT_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


class TestDatabase:
    __test__ = False

    def __init__(self, admin_url: str, name: str) -> None:
        self.name = name
        self.admin_url = with_database(admin_url, name)
        self.app_url = with_database(admin_url, name, "copilot_app", APP_PASSWORD)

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
            sql.SQL("ALTER ROLE copilot_app PASSWORD {}").format(sql.Literal(APP_PASSWORD))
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
    """A TestClient for the copilot app as `copilot_app`, with an access-grant helper."""

    def __init__(self, client, issuer, signer) -> None:
        self.client = client
        self.issuer = issuer
        self.signer = signer

    def as_user(
        self,
        tenant_id: str,
        copilot=("view",),
        ai_settings=(),
        checklists=("view", "create", "edit"),
        *,
        entity_ids: list[str] | None = None,
        location_ids: list[str] | None = None,
        checklist_ids: list[str] | None = None,
        departments: list[str] | None = None,
        checklist_tag_ids: list[str] | None = None,
        user_id: str = "1" * 32,
        name: str = "Ada Lovelace",
    ) -> dict:
        from getaudits_shared.access_grant import GrantCapsule, GrantClaims, issue_grant

        sub = f"sub-{user_id[:8]}"
        grants = {}
        if copilot:
            grants["feat:copilot"] = [f"copilot:portal:{v}" for v in copilot]
        if ai_settings:
            grants["feat:ai_settings"] = [f"ai_setting:portal:{v}" for v in ai_settings]
        if checklists:
            grants["feat:checklists"] = [f"checklist:portal:{v}" for v in checklists]
        grant = issue_grant(
            self.signer,
            GrantClaims(
                sub=sub,
                tenant_id=tenant_id,
                user_id=user_id,
                user_name=name,
                licence="FULL",
                service="copilot",
                capsules=[
                    GrantCapsule(
                        policy_id="p" * 32,
                        grants=grants,
                        entity_ids=entity_ids or [],
                        location_ids=location_ids or [],
                        checklist_ids=checklist_ids or [],
                        department_ids=departments or [],
                        checklist_tag_ids=checklist_tag_ids or [],
                    )
                ],
            ),
        )
        return {
            "Authorization": f"Bearer {self.issuer.mint(sub, tenant_id)}",
            "X-Access-Grant": grant,
        }


PROBE = "/api/copilot/test-probe"
PROBE_CALL = "/api/copilot/test-probe-call"
# A placeholder, not a real region: real ones are deployment configuration (infra test rule).
AI_REGION = "zz-model-1"


def add_probe(app) -> None:
    """A test-only route that runs the checks every model route runs first (T2, T3)."""
    from fastapi import Request
    from getaudits_copilot.access import Context
    from getaudits_copilot.guard import before_model

    @app.post(PROBE)
    async def probe(ctx: Context, request: Request) -> dict[str, bool]:
        await before_model(ctx, request)
        return {"ok": True}

    @app.post(PROBE_CALL)
    async def probe_call(ctx: Context, request: Request, tokens: int = 100) -> dict[str, int]:
        """A pretend model call of `tokens` tokens (input and output split evenly)."""
        from getaudits_copilot.guard import after_model
        from getaudits_copilot.model import ModelReply

        await before_model(ctx, request)
        usage = await after_model(
            ctx, request, ModelReply([], "end_turn", tokens // 2, tokens - tokens // 2)
        )
        return {"used": usage.used}


class FakeAnalytics:
    """The analytics internal function: `answers[op]` is a value or a function of the call's
    arguments, or an exception to raise; every call is kept."""

    def __init__(self) -> None:
        self.answers: dict = {}
        self.calls: list[tuple[str, str, dict]] = []

    async def call(self, op: str, tenant_id: str, **args):
        from getaudits_shared.internal import InternalCallError

        self.calls.append((op, tenant_id, args))
        if op not in self.answers:
            if op == "people_names":
                return []
            raise InternalCallError(f"{op} unavailable in this test")
        answer = self.answers[op]
        if isinstance(answer, Exception):
            raise answer
        return answer(args) if callable(answer) else answer


@pytest.fixture(scope="session")
def analytics_fake():
    return FakeAnalytics()


@pytest.fixture
def analytics(analytics_fake):
    analytics_fake.answers.clear()
    analytics_fake.calls.clear()
    return analytics_fake


@pytest.fixture(scope="session")
def model():
    from getaudits_copilot.model import ScriptedModelClient

    return ScriptedModelClient()


@pytest.fixture(scope="session")
def stack(migrated_db, fake_issuer, model, tmp_path_factory, analytics_fake):
    """The API app on the migrated database, with the scripted model client."""
    import asyncio

    from fastapi.testclient import TestClient
    from getaudits_copilot.app import create_app
    from getaudits_shared.access_grant import GrantVerifier, LocalSigner, jwks_of
    from getaudits_shared.auth import TokenVerifier
    from getaudits_shared.blobs import LocalBlobStore
    from getaudits_shared.db import make_pool

    blobs = LocalBlobStore(tmp_path_factory.mktemp("blobs"), b"test-secret", prefix="/api/copilot")
    verifier = TokenVerifier(
        fake_issuer.issuer,
        fake_issuer.client_id,
        fake_issuer.jwks_url,
        jwks_fetcher=fake_issuer.jwks,
    )
    signer = LocalSigner.generate()
    grants = GrantVerifier("copilot", jwks_fetcher=lambda: jwks_of(signer))
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    app = create_app(
        token_verifier=verifier,
        grant_verifier=grants,
        pool=pool,
        clock=lambda: NOW,
        model=model,
        monthly_tokens=10_000,
        ai_region=AI_REGION,
        blob_store=blobs,
        analytics=analytics_fake,
    )
    add_probe(app)
    options = {"backend_options": {"loop_factory": asyncio.SelectorEventLoop}}
    with TestClient(app, raise_server_exceptions=False, **options) as api_client:
        yield {"api": Api(api_client, fake_issuer, signer), "app": app, "blobs": blobs}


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
    """Run `await fn(cur)` inside one tenant transaction as the app role, as the sweeper would,
    and return its result."""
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
