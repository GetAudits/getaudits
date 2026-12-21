"""010 T1: the copilot app answers health without auth and `/me` from the access grant."""

from getaudits_shared.ids import new_id


def test_health(stack):
    r = stack["api"].client.get("/api/copilot/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_me_needs_a_grant_and_names_the_caller(stack):
    api = stack["api"]
    assert api.client.get("/api/copilot/me").status_code == 401
    tenant = new_id()
    r = api.client.get("/api/copilot/me", headers=api.as_user(tenant))
    assert r.status_code == 200
    assert r.json() == {"userId": "1" * 32, "userName": "Ada Lovelace", "tenantId": tenant}


def test_a_zero_allowance_is_kept_and_a_missing_one_takes_the_default():
    """CodeAnt on #426: 0 tokens a month must not become the default allowance."""
    from getaudits_copilot.app import create_app
    from getaudits_copilot.settings import DEFAULT_MONTHLY_TOKENS

    assert create_app(monthly_tokens=0).state.monthly_tokens == 0
    assert create_app().state.monthly_tokens == DEFAULT_MONTHLY_TOKENS
