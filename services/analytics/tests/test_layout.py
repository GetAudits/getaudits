"""Home layout per user (007 T10; FR-007-07; plan A12; AC-007-07)."""

from getaudits_analytics.routes.layout import PANELS

URL = "/api/analytics/layout"


def test_default_layout_shows_every_panel_the_user_may_see(api, tenant):
    body = api.client.get(URL, headers=api.as_user(tenant)).json()
    assert body == {"visible": list(PANELS), "hidden": [], "available": list(PANELS)}
    lite = api.client.get(URL, headers=api.as_user(tenant, sees=())).json()
    assert "my_actions" not in lite["visible"] and "my_upcoming" not in lite["visible"]


def test_ac_007_07_layout_is_kept_and_reset_restores_the_default(api, tenant):
    headers = api.as_user(tenant)
    visible = [p for p in PANELS if p not in ("top_failures", "score_trend")]
    visible.remove("audits_summary")
    visible.insert(0, "audits_summary")
    res = api.client.put(
        URL, json={"visible": visible, "hidden": ["top_failures", "score_trend"]}, headers=headers
    )
    assert res.status_code == 200, res.text
    # Signing in again is a new request with a new token: the layout is read back.
    again = api.client.get(URL, headers=api.as_user(tenant)).json()
    assert again["visible"] == visible
    assert again["hidden"] == ["top_failures", "score_trend"]
    reset = api.client.post(f"{URL}/reset", headers=headers).json()
    assert reset["visible"] == list(PANELS) and reset["hidden"] == []
    assert api.client.get(URL, headers=headers).json()["visible"] == list(PANELS)


def test_layouts_are_per_user(api, tenant):
    api.client.put(URL, json={"visible": ["start"], "hidden": []}, headers=api.as_user(tenant))
    other = api.client.get(URL, headers=api.as_user(tenant, uid="2" * 32)).json()
    assert other["visible"] == list(PANELS)


def test_unknown_unavailable_or_repeated_panels_are_refused(api, tenant):
    headers = api.as_user(tenant, sees=())
    for body in (
        {"visible": ["start", "weather"], "hidden": []},
        {"visible": ["my_actions"], "hidden": []},
        {"visible": ["start"], "hidden": ["start"]},
    ):
        res = api.client.put(URL, json=body, headers=headers)
        assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_layout", body


def test_a_saved_panel_without_access_is_left_out_on_read(api, tenant):
    api.client.put(
        URL, json={"visible": ["my_actions", "start"], "hidden": []}, headers=api.as_user(tenant)
    )
    lite = api.client.get(URL, headers=api.as_user(tenant, sees=())).json()
    assert lite["visible"][0] == "start" and "my_actions" not in lite["visible"]
