"""The Razorpay set-up command against the fake Razorpay (022 T6; FR-022-09; AC-022-06)."""

import importlib.util
import json
import os
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from getaudits_platform.billing import PLANS_FILE, bundled_catalogue
from getaudits_shared.testing.fake_razorpay import FakeRazorpay, make_handler

_spec = importlib.util.spec_from_file_location(
    "razorpay_setup", Path(__file__).resolve().parents[1] / "razorpay_setup.py"
)
razorpay_setup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(razorpay_setup)


@pytest.fixture
def fake(monkeypatch):
    rzp = FakeRazorpay("rzp_test_1", "key-secret-value", "http://127.0.0.1:1/x", "w", "http://x")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(rzp))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_1")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "key-secret-value")
    rzp.url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    yield rzp
    server.shutdown()
    server.server_close()


def _args(fake, tmp_path) -> list[str]:
    plans = tmp_path / "plans.json"
    if not plans.exists():
        plans.write_text(PLANS_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    out = tmp_path / "secret.json"
    return [
        "--stage",
        "dev",
        "--secret-out",
        str(out),
        "--plans",
        str(plans),
        "--base-url",
        fake.url,
    ]


def test_running_twice_makes_each_plan_once(fake, tmp_path, capsys):
    args = _args(fake, tmp_path)
    assert razorpay_setup.main(args) == 0
    first = json.loads((tmp_path / "secret.json").read_text(encoding="utf-8"))
    assert razorpay_setup.main(args) == 0
    assert len(fake.plans) == 4
    assert {(p["period"], p["item"]["amount"]) for p in fake.plans} == {
        ("monthly", 69900),
        ("yearly", 670800),
        ("monthly", 199900),
        ("yearly", 1918800),
    }
    catalogue = bundled_catalogue("dev", tmp_path / "plans.json")
    ids = {c.provider_plan_id for p in catalogue.plans for c in p.cycles.values()}
    assert ids == {p["id"] for p in fake.plans}
    second = json.loads((tmp_path / "secret.json").read_text(encoding="utf-8"))
    assert first == second and set(second) == {"keyId", "keySecret", "webhookSecret"}
    printed = capsys.readouterr().out
    assert "already there" in printed
    assert "key-secret-value" not in printed and second["webhookSecret"] not in printed


def test_a_new_price_makes_a_new_plan(fake, tmp_path):
    args = _args(fake, tmp_path)
    assert razorpay_setup.main(args) == 0
    plans = tmp_path / "plans.json"
    raw = json.loads(plans.read_text(encoding="utf-8"))
    raw["plans"][0]["cycles"]["monthly"]["amountPaise"] = 79900
    plans.write_text(json.dumps(raw), encoding="utf-8")
    assert razorpay_setup.main(args) == 0
    assert len(fake.plans) == 5
    price = bundled_catalogue("dev", plans).plan("starter").cycles["monthly"]
    assert price.provider_plan_id == fake.plans[-1]["id"]


def test_it_refuses_missing_or_live_keys_and_a_secret_in_the_repository(
    fake, tmp_path, monkeypatch
):
    args = _args(fake, tmp_path)
    inside = [*args]
    inside[3] = str(razorpay_setup.ROOT / "secret.json")
    assert razorpay_setup.main(inside) == 1
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "wrong")
    assert razorpay_setup.main(args) == 1
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_live_1")
    assert razorpay_setup.main(args) == 1
    monkeypatch.delenv("RAZORPAY_KEY_ID")
    assert razorpay_setup.main(args) == 1
    assert fake.plans == []


def test_prod_refuses_test_keys(fake, tmp_path):
    args = _args(fake, tmp_path)
    args[1] = "prod"
    assert razorpay_setup.main(args) == 1
    assert fake.plans == [] and not (tmp_path / "secret.json").exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows has no owner-only file mode")
def test_a_secret_file_from_before_becomes_owner_only(tmp_path):
    out = tmp_path / "secret.json"
    out.write_text("{}", encoding="utf-8")
    out.chmod(0o644)
    razorpay_setup.write_secret(out, "id", "secret")
    assert out.stat().st_mode & 0o777 == 0o600
