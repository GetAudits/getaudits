"""Fixtures: a fresh migrated database per session and connections as each role (006 T23)."""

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

NOTIFICATIONS_DIR = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
APP_PASSWORD = "notifications-app-local-test"  # throwaway, local test cluster only


def with_database(url: str, dbname: str, user: str | None = None, password: str | None = None):
    parsed = make_url(url).set(database=dbname)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    cfg = Config(str(NOTIFICATIONS_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(NOTIFICATIONS_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


class TestDatabase:
    __test__ = False

    def __init__(self, admin_url: str, name: str) -> None:
        self.name = name
        self.admin_url = with_database(admin_url, name)
        self.app_url = with_database(admin_url, name, "notifications_app", APP_PASSWORD)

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
            sql.SQL("ALTER ROLE notifications_app PASSWORD {}").format(sql.Literal(APP_PASSWORD))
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
    """A TestClient for the notifications app as `notifications_app`, with a grant helper."""

    def __init__(self, client, issuer, signer) -> None:
        self.client = client
        self.issuer = issuer
        self.signer = signer

    def as_user(
        self,
        tenant_id: str,
        actions=("notification_setting:portal:view",),
        *,
        entity_ids: list[str] | None = None,
        location_ids: list[str] | None = None,
        checklist_ids: list[str] | None = None,
        departments: list[str] | None = None,
        tags: list[str] | None = None,
        name: str = "Ada Lovelace",
        distribution: tuple[str, ...] = (),
        user_id: str = "1" * 32,
    ) -> dict:
        from getaudits_shared.access_grant import GrantCapsule, GrantClaims, issue_grant

        uid = user_id
        sub = f"sub-{uid[:8]}"
        grant = issue_grant(
            self.signer,
            GrantClaims(
                sub=sub,
                tenant_id=tenant_id,
                user_id=uid,
                user_name=name,
                licence="FULL",
                service="notifications",
                capsules=[
                    GrantCapsule(
                        policy_id="p" * 32,
                        grants={
                            **({"feat:notifications_admin": list(actions)} if actions else {}),
                            **({"feat:distribution": list(distribution)} if distribution else {}),
                        },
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


class FakeMail:
    """The email transport for tests: keeps every email it was given."""

    def __init__(self) -> None:
        self.sent: list = []

    def send(self, email) -> str:
        self.sent.append(email)
        return f"msg-{len(self.sent)}"


MAIL = FakeMail()


class Directory:
    """The platform's `audience` operation for tests: everyone, people by role and by location;
    `down` makes the platform unreachable."""

    def __init__(self) -> None:
        self.everyone: list[str] = []
        self.by_role: dict[str, list[str]] = {}
        self.by_location: dict[str, list[str]] = {}
        self.down = False

    async def call(self, op, tenant_id, **args):
        from getaudits_shared.internal import InternalCallError

        if self.down:
            raise InternalCallError("down")
        assert op == "audience"
        roles, locations = args.get("roles") or [], args.get("location_ids") or []
        if not roles and not locations:
            ids = list(self.everyone)
        else:
            ids = sorted(
                {u for r in roles for u in self.by_role.get(r, [])}
                | {u for loc in locations for u in self.by_location.get(loc, [])}
            )
        if args.get("user_id"):
            ids = [u for u in ids if u == args["user_id"]]
        return {"user_ids": ids, "count": len(ids)}


DIRECTORY = Directory()


class Receiver:
    """The webhook transport for tests: keeps each post and answers with the next status queued
    for its address (200 when none is; None for no answer)."""

    def __init__(self) -> None:
        self.posts: list[dict] = []
        self.statuses: dict[str, list[int | None]] = {}

    async def post(self, url: str, body: bytes, headers: dict[str, str]):
        from getaudits_notifications.webhooks import Answer

        self.posts.append({"url": url, "body": body, "headers": headers})
        queued = self.statuses.get(url) or []
        status = queued.pop(0) if queued else 200
        if status is None:
            return Answer(None, 5, "No answer within 10 seconds")
        return Answer(status, 12, None)


RECEIVER = Receiver()
# Test-only AES key; production reads GETAUDITS_WEBHOOK_KEY from Secrets Manager.
WEBHOOK_KEY = bytes(range(32))
HOSTS = {
    "hooks.example.com": ["93.184.216.34"],
    "inside.example.com": ["10.0.0.5"],
    "mixed.example.com": ["93.184.216.34", "169.254.169.254"],
}


async def resolve(host: str, port: int) -> list[str]:
    if host not in HOSTS:
        raise OSError("not found")
    return HOSTS[host]


@pytest.fixture(scope="session")
def api(migrated_db, fake_issuer):
    import asyncio

    from fastapi.testclient import TestClient
    from getaudits_notifications.app import create_app
    from getaudits_notifications.internal import Platform
    from getaudits_notifications.webhooks import Vault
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
    grants = GrantVerifier("notifications", jwks_fetcher=lambda: jwks_of(signer))
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    app = create_app(
        token_verifier=verifier,
        grant_verifier=grants,
        pool=pool,
        clock=lambda: NOW,
        mail=MAIL,
        platform=Platform(DIRECTORY),
        webhook_vault=Vault(WEBHOOK_KEY),
        webhook_resolver=resolve,
        webhook_transport=RECEIVER,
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
