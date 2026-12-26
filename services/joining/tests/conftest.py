"""Fixtures: a fresh migrated database, a platform that answers as told, and an email box
(033 T2)."""

import asyncio
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from getaudits_joining.access import Tools
from getaudits_joining.app import create_app
from getaudits_joining.links import Links
from getaudits_joining.platform import Platform
from getaudits_shared.access_grant import (
    GrantCapsule,
    GrantClaims,
    GrantVerifier,
    LocalSigner,
    issue_grant,
    jwks_of,
)
from getaudits_shared.auth import TokenVerifier
from getaudits_shared.db import make_pool
from getaudits_shared.ids import new_id
from getaudits_shared.internal import InternalCallError, InternalRefusal
from getaudits_shared.testing import fixtures as shared_fixtures
from psycopg import sql
from sqlalchemy.engine import make_url

anyio_backend = shared_fixtures.anyio_backend
fake_issuer = shared_fixtures.fake_issuer
pg_url = shared_fixtures.pg_url

JOINING_DIR = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
APP_PASSWORD = "joining-app-local-test"  # throwaway, local test cluster only


def with_database(url: str, dbname: str, user: str | None = None, password: str | None = None):
    parsed = make_url(url).set(database=dbname)
    if user:
        parsed = parsed.set(username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def alembic_config(url: str) -> Config:
    cfg = Config(str(JOINING_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(JOINING_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


class TestDatabase:
    __test__ = False

    def __init__(self, admin_url: str, name: str) -> None:
        self.name = name
        self.admin_url = with_database(admin_url, name)
        self.app_url = with_database(admin_url, name, "joining_app", APP_PASSWORD)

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
            sql.SQL("ALTER ROLE joining_app PASSWORD {}").format(sql.Literal(APP_PASSWORD))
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


class FakePlatform:
    """Answers as the platform's internal function does, and remembers what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.refuse: dict[str, InternalRefusal] = {}
        self.down = False
        self.staff_role = "product_owner"
        self.product_owners = 1
        self.emails_in_use: set[str] = set()
        self.made: dict[str, dict] = {}

    async def call(self, op: str, tenant_id: str, **args):
        self.calls.append((op, tenant_id, args))
        if self.down:
            raise InternalCallError("no answer")
        if op in self.refuse:
            raise self.refuse[op]
        return getattr(self, op)(**args)

    def asked(self, op: str) -> list[dict]:
        return [args for name, _, args in self.calls if name == op]

    def may_invite(self, user_id, people, waiting):
        answers = []
        for p in people:
            if p.get("user_id"):
                known = {
                    "email": "old@example.com",
                    "first_name": "Old",
                    "last_name": "Way",
                    "licence_type": "LITE",
                    "role_id": "e" * 32,
                    "location_ids": [],
                }
            else:
                known = {"email": p["email"].lower()}
            used = known["email"] in self.emails_in_use
            answers.append(
                {
                    **known,
                    "code": "email_in_use" if used else None,
                    "message": "This address already has an account." if used else None,
                    "role_name": "Auditor",
                    "location_names": ["Alfama"] if p.get("location_ids") else [],
                }
            )
        inviter = {"name": "Amelia Hart", "email": "amelia@example.com"}
        return {"people": answers, "company": "Harbour & Vale", "inviter": inviter}

    def staff_invite(self, user_id, kind=None, trial_days=None, role=None, email=None, note=None):
        if self.staff_role is None:
            raise InternalRefusal("not_found", "Not found.")
        if kind == "staff" and self.staff_role != "product_owner":
            raise InternalRefusal("forbidden", "Only the product owner can invite colleagues.")
        if kind == "company" and self.staff_role != "product_owner" and trial_days != 14:
            raise InternalRefusal("trial_length", "Staff can offer a 14 day trial.")
        return {
            "name": "Sam Boss",
            "email": "sam@example.com",
            "role": self.staff_role,
            "product_owners": self.product_owners,
        }

    def _join(self, invitation_id, email, **_):
        made = {"user_id": uuid.uuid4().hex, "email": email, "company_code": "harbour-vale"}
        return self.made.setdefault(invitation_id, made)

    join_person = join_staff = join_company = _join


class MailBox:
    def __init__(self) -> None:
        self.sent: list = []
        self.broken = False

    def send(self, email):
        if self.broken:
            raise RuntimeError(f"cannot send to {email.to}")
        self.sent.append(email)
        return "id"

    def to(self, address: str) -> list:
        return [e for e in self.sent if e.to == address]

    def link(self, address: str) -> str:
        """The end of the link in the last email to this address."""
        return re.search(r"/join#(\S+)", self.to(address)[-1].text)[1]


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


class Api:
    """A TestClient for the joining app as `joining_app`, with an access-grant helper."""

    def __init__(self, client, issuer, signer, pool_url) -> None:
        self.client = client
        self.issuer = issuer
        self.signer = signer
        self.url = pool_url

    def as_user(
        self,
        tenant_id: str,
        users=("view", "create", "edit"),
        *,
        user_id: str = "1" * 32,
        name: str = "Amelia Hart",
    ) -> dict:
        sub = f"sub-{user_id[:8]}"
        grants = {"feat:users": [f"user:portal:{v}" for v in users]}
        grant = issue_grant(
            self.signer,
            GrantClaims(
                sub=sub,
                tenant_id=tenant_id,
                user_id=user_id,
                user_name=name,
                licence="FULL",
                service="joining",
                capsules=[GrantCapsule(policy_id="p" * 32, grants=grants)] if users else [],
            ),
        )
        return {
            "Authorization": f"Bearer {self.issuer.mint(sub, tenant_id)}",
            "X-Access-Grant": grant,
        }


@pytest.fixture(scope="session")
def api(migrated_db, fake_issuer):
    verifier = TokenVerifier(
        fake_issuer.issuer,
        fake_issuer.client_id,
        fake_issuer.jwks_url,
        jwks_fetcher=fake_issuer.jwks,
    )
    signer = LocalSigner.generate()
    grants = GrantVerifier("joining", jwks_fetcher=lambda: jwks_of(signer))
    pool = make_pool(conninfo=migrated_db.app_url, min_size=1, max_size=4)
    app = create_app(token_verifier=verifier, grant_verifier=grants, pool=pool)
    with TestClient(
        app,
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
        raise_server_exceptions=False,
    ) as client:
        yield Api(client, fake_issuer, signer, migrated_db.app_url)


@pytest.fixture
def world(api):
    """Two organisations nobody else uses, a fresh platform, email box and clock."""
    state = api.client.app.state
    platform, mail, clock = FakePlatform(), MailBox(), Clock()
    state.platform = Platform(platform)
    state.tools = Tools(Links("k" * 40, "https://app.example.com"), mail)
    state.clock = clock
    a, b = new_id(), new_id()
    return SimpleNamespace(
        client=api.client,
        a=a,
        b=b,
        me=api.as_user(a),
        them=api.as_user(b),
        as_user=api.as_user,
        platform=platform,
        mail=mail,
        clock=clock,
        tools=state.tools,
        url=api.url,
        address=f"203.0.113.{uuid.uuid4().hex[:8]}",
    )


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
