"""Fixtures: a fresh migrated database per session, two tenants, connections as each role."""

import re
import uuid
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from getaudits_shared.ids import new_id
from getaudits_shared.testing import fixtures as shared_fixtures
from psycopg import sql
from sqlalchemy.engine import make_url

# Shared fixtures, bound as plain names so pytest finds them.
anyio_backend = shared_fixtures.anyio_backend
fake_issuer = shared_fixtures.fake_issuer
pg_url = shared_fixtures.pg_url
tenant_factory = shared_fixtures.tenant_factory

PLATFORM_DIR = Path(__file__).resolve().parents[1]
APP_PASSWORD = "platform-app-local-test"  # throwaway, local test cluster only


def with_database(url: str, dbname: str, user: str | None = None, password: str | None = None):
    parsed = make_url(url).set(database=dbname)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    cfg = Config(str(PLATFORM_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(PLATFORM_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


class TestDatabase:
    __test__ = False

    def __init__(self, admin_url: str, name: str) -> None:
        self.name = name
        self.admin_url = with_database(admin_url, name)
        self.app_url = with_database(admin_url, name, "platform_app", APP_PASSWORD)

    def admin(self) -> psycopg.Connection:
        return psycopg.connect(self.admin_url, autocommit=True)

    def app(self) -> psycopg.Connection:
        return psycopg.connect(self.app_url)

    def make_tenant(self, code: str | None = None) -> str:
        """Create a tenant and seed its defaults (as the superuser, which skips RLS)."""
        tenant_id = new_id()
        code = code or f"T{tenant_id[:6]}"
        with self.admin() as conn, conn.transaction():
            conn.execute(
                sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant_id)),
            )
            conn.execute(
                "INSERT INTO platform.tenants (id, name, code) VALUES (%s, %s, %s)",
                (tenant_id, f"Tenant {code}", code),
            )
            conn.execute("SELECT platform.seed_tenant_defaults(%s)", (tenant_id,))
        return tenant_id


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
            sql.SQL("ALTER ROLE platform_app PASSWORD {}").format(sql.Literal(APP_PASSWORD))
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


@pytest.fixture(scope="session")
def tenants(migrated_db):
    return migrated_db.make_tenant("A"), migrated_db.make_tenant("B")


@pytest.fixture
def make_alembic_config():
    return alembic_config


@pytest.fixture
def reset_app_password():
    return set_app_password


@pytest.fixture(scope="session")
def seed_factory(migrated_db):
    """Make two fresh demo tenants (see getaudits_platform.seed); a module that changes data
    takes its own pair so other modules keep the seeded counts."""
    from getaudits_platform.seed import seed_demo

    def make() -> dict:
        return seed_demo(migrated_db.admin_url, prefix=f"S{uuid.uuid4().hex[:4].upper()}")

    return make


@pytest.fixture(scope="session")
def seeded(seed_factory):
    """Two demo tenants, read only: tests must not change them."""
    return seed_factory()


class Api:
    """A TestClient for the platform app, connected as `platform_app`, with token helpers."""

    def __init__(self, client, issuer, identity, grant_signer=None) -> None:
        self.client = client
        self.issuer = issuer
        self.identity = identity
        self.grant_signer = grant_signer

    def headers(self, sub: str, tenant_id: str, company_id: str | None = None) -> dict:
        h = {"Authorization": f"Bearer {self.issuer.mint(sub, tenant_id)}"}
        if company_id:
            h["X-Company-Id"] = company_id
        return h

    def as_user(self, tenant: dict, kind: str, company_id: str | None = None) -> dict:
        return self.headers(tenant["users"][kind]["sub"], tenant["tenant_id"], company_id)


@pytest.fixture(scope="session")
def api(migrated_db, fake_issuer):
    import asyncio

    from fastapi.testclient import TestClient
    from getaudits_platform.app import create_app
    from getaudits_platform.identity import FakeIdentity
    from getaudits_shared.access_grant import LocalSigner
    from getaudits_shared.auth import TokenVerifier
    from getaudits_shared.db import make_pool

    verifier = TokenVerifier(
        fake_issuer.issuer,
        fake_issuer.client_id,
        fake_issuer.jwks_url,
        jwks_fetcher=fake_issuer.jwks,
    )
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    identity = FakeIdentity()
    signer = LocalSigner.generate()
    app = create_app(token_verifier=verifier, pool=pool, identity=identity, grant_signer=signer)
    with TestClient(
        app,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
        raise_server_exceptions=False,
    ) as client:
        yield Api(client, fake_issuer, identity, signer)


@pytest.fixture(scope="session")
def schedules_user(migrated_db):
    """Factory: a LITE user whose one permission set grants the schedules actions given,
    limited to the companies and locations given (004 tests)."""
    from psycopg.types.json import Jsonb

    def make(tenant, grants, *, entity_ids=(), location_ids=(), feature="feat:schedules"):
        tid = tenant["tenant_id"]
        policy, role, user = new_id(), new_id(), new_id()
        payload = {
            "entityIds": list(entity_ids),
            "locationIds": list(location_ids),
            "policies": {feature: {"actionScopes": {a: {} for a in grants}}},
        }
        sub = f"sched-{user[:8]}"
        with migrated_db.admin() as conn, conn.transaction():
            conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tid)))
            conn.execute(
                "INSERT INTO platform.policies (id, tenant_id, name, licence_type, policy_payload)"
                " VALUES (%s, %s, %s, 'LITE', %s)",
                (policy, tid, f"Sched {policy[:6]}", Jsonb(payload)),
            )
            conn.execute(
                "INSERT INTO platform.roles (id, tenant_id, name, licence_type)"
                " VALUES (%s, %s, %s, 'LITE')",
                (role, tid, f"Sched {role[:6]}"),
            )
            conn.execute(
                "INSERT INTO platform.role_policies (tenant_id, role_id, policy_id)"
                " VALUES (%s, %s, %s)",
                (tid, role, policy),
            )
            conn.execute(
                "INSERT INTO platform.users (id, tenant_id, auth_subject, name, licence_type)"
                " VALUES (%s, %s, %s, %s, 'LITE')",
                (user, tid, sub, f"Person {user[:6]}"),
            )
            conn.execute(
                "INSERT INTO platform.user_roles (tenant_id, user_id, role_id) VALUES (%s, %s, %s)",
                (tid, user, role),
            )
        return {"id": user, "sub": sub}

    return make


@pytest.fixture(scope="session")
def audits_user(schedules_user):
    """Factory: a LITE user whose one permission set grants the audits actions given (005)."""

    def make(tenant, grants, *, entity_ids=(), location_ids=()):
        return schedules_user(
            tenant, grants, entity_ids=entity_ids, location_ids=location_ids, feature="feat:audits"
        )

    return make
