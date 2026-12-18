"""Pytest fixtures for services. Import them in a conftest.py; never import in production code."""

import asyncio
import os
from collections.abc import Callable

import pytest

from getaudits_shared.ids import new_id
from getaudits_shared.testing.fake_issuer import FakeIssuer

DEFAULT_TEST_URL = "postgresql://postgres:postgres@localhost:5433/getaudits"  # local compose only


@pytest.fixture
def anyio_backend():
    # psycopg's async mode cannot use the Windows proactor loop, so ask for the selector loop.
    return ("asyncio", {"loop_factory": asyncio.SelectorEventLoop})


@pytest.fixture(scope="session")
def pg_url() -> str:
    """Admin connection url of the local test Postgres (docker compose up -d)."""
    return os.environ.get("GETAUDITS_TEST_DATABASE_URL", DEFAULT_TEST_URL)


@pytest.fixture
def tenant_factory() -> Callable[[], str]:
    return new_id


@pytest.fixture(scope="session")
def fake_issuer() -> FakeIssuer:
    return FakeIssuer()
