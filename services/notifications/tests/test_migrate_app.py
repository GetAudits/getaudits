"""006 T23: the migration app the notifications migration function runs (same contract as actions).

The pipeline invokes the function; the Lambda Web Adapter posts the event to /events. The app
upgrades the notifications schema to head and sets the notifications_app password from the
app secret.
"""

from pathlib import Path

import psycopg
from fastapi.testclient import TestClient
from getaudits_notifications.migrate_app import create_migrate_app
from sqlalchemy.engine import make_url

NOTIFICATIONS_DIR = Path(__file__).resolve().parents[1]
# The same throwaway password conftest gives notifications_app: the role is cluster wide.
APP_PASSWORD = "notifications-app-local-test"


def with_database(url: str, dbname: str, user: str, password: str) -> str:
    parsed = make_url(url).set(database=dbname, username=user, password=password)
    return parsed.render_as_string(hide_password=False)


def client(url: str, password: str = APP_PASSWORD) -> TestClient:
    return TestClient(
        create_migrate_app(
            database_url=url, app_password=password, migrations_dir=NOTIFICATIONS_DIR / "migrations"
        )
    )


def test_health_answers_without_touching_the_database():
    r = client("postgresql://nobody@127.0.0.1:1/none").get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_event_upgrades_an_empty_database_and_sets_the_app_password(empty_db):
    r = client(empty_db.admin_url).post("/events", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["revision"]
    with empty_db.admin() as conn:
        row = conn.execute("SELECT version_num FROM notifications.alembic_version").fetchone()
    assert row is not None and row[0] == body["revision"]
    app_url = with_database(empty_db.admin_url, empty_db.name, "notifications_app", APP_PASSWORD)
    with psycopg.connect(app_url) as conn:
        assert conn.execute("SELECT current_user").fetchone() == ("notifications_app",)


def test_running_twice_is_safe(empty_db):
    c = client(empty_db.admin_url)
    first = c.post("/events", json={}).json()
    second = c.post("/events", json={}).json()
    assert first["revision"] == second["revision"]


def test_failure_answers_500_without_the_connection_details():
    r = client("postgresql://postgres:secret-value@127.0.0.1:1/none").post("/events", json={})
    assert r.status_code == 500
    assert r.json()["status"] == "failed"
    assert "secret-value" not in r.text


def test_app_password_is_required():
    r = client("postgresql://postgres@127.0.0.1:1/none", password="").post("/events", json={})
    assert r.status_code == 500
    assert "password" in r.json()["error"]
