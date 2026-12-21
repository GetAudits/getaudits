"""Fixtures: a fresh migrated database per session and connections as each role (009 T8)."""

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

MEDIA_DIR = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
APP_PASSWORD = "media-app-local-test"  # throwaway, local test cluster only


def with_database(url: str, dbname: str, user: str | None = None, password: str | None = None):
    parsed = make_url(url).set(database=dbname)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    cfg = Config(str(MEDIA_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(MEDIA_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


class TestDatabase:
    __test__ = False

    def __init__(self, admin_url: str, name: str) -> None:
        self.name = name
        self.admin_url = with_database(admin_url, name)
        self.app_url = with_database(admin_url, name, "media_app", APP_PASSWORD)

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
        conn.execute(sql.SQL("ALTER ROLE media_app PASSWORD {}").format(sql.Literal(APP_PASSWORD)))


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
    """A TestClient for the media app as `media_app`, with an access-grant helper."""

    def __init__(self, client, issuer, signer) -> None:
        self.client = client
        self.issuer = issuer
        self.signer = signer

    def as_user(
        self,
        tenant_id: str,
        media=("view", "create"),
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
        grants = {"feat:media": [f"media:portal:{v}" for v in media]} if media else {}
        grant = issue_grant(
            self.signer,
            GrantClaims(
                sub=sub,
                tenant_id=tenant_id,
                user_id=user_id,
                user_name=name,
                licence="FULL",
                service="media",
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


class FakeOwners:
    """Stands in for the audits and actions internal functions: a link per known file."""

    def __init__(self) -> None:
        self.files: dict[tuple[str, str], str] = {}
        self.calls: list[tuple[str, str, str]] = []

    def transport(self, owner: str):
        from getaudits_shared.internal import InternalRefusal

        outer = self

        class _T:
            async def call(self, op: str, tenant_id: str, **args):
                assert op == "media_link"
                outer.calls.append((owner, tenant_id, args["file_id"]))
                url = outer.files.get((owner, args["file_id"]))
                if url is None:
                    raise InternalRefusal("not_found", "No such file in the gallery.")
                return {"url": url}

        return _T()


@pytest.fixture(scope="session")
def owners():
    return FakeOwners()


PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00"
    b"\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
)


class FakeFetch:
    """Photo bytes by link, as the owners' short links would give them."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, url: str) -> bytes | None:
        self.urls.append(url)
        return PNG if url.endswith(".png") else None


@pytest.fixture(scope="session")
def fetch():
    return FakeFetch()


@pytest.fixture(scope="session")
def files(tmp_path_factory):
    from getaudits_media.files import API_PREFIX
    from getaudits_shared.blobs import LocalBlobStore

    return LocalBlobStore(tmp_path_factory.mktemp("media-files"), b"test-secret", prefix=API_PREFIX)


@pytest.fixture(scope="session")
def stack(migrated_db, fake_issuer, owners, files, fetch):
    """The API and consumer apps on the migrated database."""
    import asyncio

    from fastapi.testclient import TestClient
    from getaudits_media.app import create_app
    from getaudits_media.consumer_app import create_media_consumer_app
    from getaudits_media.make import Maker
    from getaudits_media.owners import Owners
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
    grants = GrantVerifier("media", jwks_fetcher=lambda: jwks_of(signer))
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=2)
    app = create_app(
        token_verifier=verifier,
        grant_verifier=grants,
        pool=pool,
        clock=lambda: NOW,
        owners=Owners(
            {"audits": owners.transport("audits"), "actions": owners.transport("actions")}
        ),
        files=files,
    )
    maker = Maker(
        owners=Owners(
            {"audits": owners.transport("audits"), "actions": owners.transport("actions")}
        ),
        store=files,
        fetch=fetch,
        compress=False,
    )
    consumer = create_media_consumer_app(maker, database_url=migrated_db.app_url)
    options = {"backend_options": {"loop_factory": asyncio.SelectorEventLoop}}
    with (
        TestClient(app, raise_server_exceptions=False, **options) as api_client,
        TestClient(consumer, **options) as consumer_client,
    ):
        yield {"api": Api(api_client, fake_issuer, signer), "consumer": consumer_client}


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
