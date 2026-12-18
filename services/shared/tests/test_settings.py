import pytest
from getaudits_shared.settings import BaseServiceSettings
from pydantic import ValidationError

REQUIRED = {
    "GETAUDITS_DATABASE_URL": "postgresql://u:p@localhost/db",
    "GETAUDITS_REGION": "test-region-1",
    "GETAUDITS_COGNITO_ISSUER": "https://issuer.example.test",
    "GETAUDITS_COGNITO_CLIENT_ID": "client",
    "GETAUDITS_JWKS_URL": "https://issuer.example.test/jwks.json",
}


def test_reads_environment(monkeypatch):
    for key, value in REQUIRED.items():
        monkeypatch.setenv(key, value)
    s = BaseServiceSettings()
    assert s.region == "test-region-1"
    assert s.log_level == "INFO"


def test_region_has_no_default(monkeypatch):
    for key, value in REQUIRED.items():
        if key != "GETAUDITS_REGION":
            monkeypatch.setenv(key, value)
    monkeypatch.delenv("GETAUDITS_REGION", raising=False)
    with pytest.raises(ValidationError) as info:
        BaseServiceSettings(_env_file=None)
    assert "region" in str(info.value)
