"""Due date extensions (006 T9; FR-006-12, 13; AC-006-04)."""

from datetime import datetime, timedelta

from getaudits_actions.access import APPROVE_EXTENSION, EDIT, OTHERS, VIEW

from .test_lifecycle import ACTIONS, post, raised, worker

EXTENSIONS = "/api/actions/extensions"
APPROVER = (VIEW, OTHERS, APPROVE_EXTENSION)


def later(action: dict, days: int) -> str:
    due = datetime.fromisoformat(action["dueAt"].replace("Z", "+00:00"))
    return (due + timedelta(days=days)).isoformat()


def ask(api, action, headers, days=5, reason="Parts arrive next week"):
    return api.client.post(
        f"{ACTIONS}/{action['id']}/extensions",
        json={"requestedDueAt": later(action, days), "reason": reason},
        headers=headers,
    )


def approver(api, tenant, actions=APPROVER, user_id="8" * 32, name="Alex Approver"):
    return api.as_user(tenant, actions, user_id=user_id, name=name)


def decide(api, extension, verb, headers, body=None):
    return api.client.post(
        f"{EXTENSIONS}/{extension['id']}/{verb}", json=body or {}, headers=headers
    )


def test_approved_extension_moves_the_due_date(api, tenant, platform, db_rows):
    """AC-006-04."""
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    r = ask(api, action, h)
    assert r.status_code == 201, r.text
    extension = r.json()
    assert (extension["status"], extension["requestedByName"]) == ("pending", "Bea Brown")
    r = ask(api, action, h, days=6)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "extension_pending"
    a = approver(api, tenant)
    r = decide(api, extension, "approve", a, {"note": "Fine"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["decidedByName"]) == ("approved", "Alex Approver")
    moved = api.client.get(f"{ACTIONS}/{action['id']}", headers=h).json()
    assert moved["dueAt"] == later(action, 5).replace("+00:00", "Z")
    listed = api.client.get(EXTENSIONS, params={"tab": "approved"}, headers=a).json()
    assert [e["id"] for e in listed["items"]] == [extension["id"]]
    assert listed["counts"] == {"all": 1, "pending": 0, "approved": 1, "rejected": 0}
    assert ask(api, moved, h).status_code == 201
    changes = sorted(
        r["data"]["data"]["change"]
        for r in db_rows(
            tenant,
            "SELECT data FROM actions.outbox WHERE data->'data'->>'action_id' = %s",
            (action["id"],),
        )
    )
    assert changes == [
        "extension_approved",
        "extension_requested",
        "extension_requested",
        "raised",
    ]


def test_rejected_extension_keeps_the_due_date_and_needs_a_reason(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    extension = ask(api, action, worker(api, tenant, person)).json()
    a = approver(api, tenant)
    assert decide(api, extension, "reject", a, {"reason": "no"}).status_code == 422
    r = decide(api, extension, "reject", a, {"reason": "Use the spare hinge"})
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["decisionNote"]) == ("rejected", "Use the spare hinge")
    after = api.client.get(f"{ACTIONS}/{action['id']}", headers=a).json()
    assert after["dueAt"] == action["dueAt"]
    assert decide(api, extension, "approve", a).status_code == 409


def test_requests_need_the_setting_an_assignee_a_reason_and_a_later_date(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    assert ask(api, action, h, reason="").status_code == 422
    assert ask(api, action, h, days=-1).status_code == 422
    stranger = api.as_user(tenant, (VIEW, EDIT), user_id="4" * 32)
    assert ask(api, action, stranger).status_code == 404

    off, _, person = raised(api, tenant, platform, settings={"allowExtensionRequests": False})
    r = ask(api, off, worker(api, tenant, person))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "extensions_off"


def test_listed_approvers_decide_instead_of_the_grant(api, tenant, platform):
    named = "9" * 32
    action, _, person = raised(api, tenant, platform, settings={"extensionApprovers": [named]})
    extension = ask(api, action, worker(api, tenant, person)).json()
    granted = approver(api, tenant)
    r = decide(api, extension, "approve", granted)
    assert r.status_code == 403
    listed = approver(api, tenant, (VIEW,), user_id=named, name="Nia Named")
    assert decide(api, extension, "approve", listed).status_code == 200


def test_nobody_decides_their_own_request(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    both = worker(api, tenant, person, (VIEW, EDIT, OTHERS, APPROVE_EXTENSION))
    extension = ask(api, action, both).json()
    r = decide(api, extension, "approve", both)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "own_request"


def test_review_list_tabs_and_search(api, tenant, platform):
    """FR-006-13."""
    first, _, p1 = raised(api, tenant, platform)
    second, _, p2 = raised(api, tenant, platform, assignee_name="Cal Cook")
    one = ask(api, first, worker(api, tenant, p1), reason="Parts arrive next week").json()
    ask(api, second, worker(api, tenant, p2), reason="Contractor on leave")
    a = approver(api, tenant)
    decide(api, one, "reject", a, {"reason": "Use the spare hinge"})

    def ids(**params):
        r = api.client.get(EXTENSIONS, params=params, headers=a)
        assert r.status_code == 200, r.text
        return [e["actionNumber"] for e in r.json()["items"]]

    assert sorted(ids()) == sorted([first["number"], second["number"]])
    assert ids(tab="pending") == [second["number"]]
    assert ids(tab="rejected") == [first["number"]]
    assert ids(search="contractor") == [second["number"]]
    assert ids(search=first["number"]) == [first["number"]]
    assert ids(search="cal cook") == [second["number"]]
    # Someone with no view of these actions and no approve grant sees none of them.
    nobody = api.as_user(tenant, (VIEW,), user_id="4" * 32)
    assert api.client.get(EXTENSIONS, headers=nobody).json()["items"] == []


def test_action_lists_its_extensions(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    extension = ask(api, action, h).json()
    r = api.client.get(f"{ACTIONS}/{action['id']}/extensions", headers=h)
    assert [e["id"] for e in r.json()] == [extension["id"]]


def test_no_request_on_a_submitted_action(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    api.client.put(
        f"{ACTIONS}/{action['id']}/resolution",
        json={"rootCause": "Worn", "resolutionSummary": "Replaced"},
        headers=h,
    )
    assert post(api, f"{action['id']}/submit", h).status_code == 200
    assert ask(api, action, h).status_code == 409


def test_review_list_says_who_may_decide_each_request(api, tenant, platform):
    """FR-006-13: the screen offers Approve and Reject only where the service would allow them."""
    action, _, person = raised(api, tenant, platform)
    asker = worker(api, tenant, person, (VIEW, EDIT, OTHERS, APPROVE_EXTENSION))
    ask(api, action, asker)

    def decidable(headers):
        r = api.client.get(EXTENSIONS, headers=headers)
        assert r.status_code == 200, r.text
        return [e["canDecide"] for e in r.json()["items"]]

    assert decidable(approver(api, tenant)) == [True]
    # Nobody decides their own request, even with the grant.
    assert decidable(asker) == [False]
    # A viewer who may see the action but not decide.
    assert decidable(api.as_user(tenant, (VIEW, OTHERS), user_id="5" * 32)) == [False]


def test_decided_requests_are_not_decidable(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    extension = ask(api, action, worker(api, tenant, person)).json()
    a = approver(api, tenant)
    decide(api, extension, "approve", a)
    items = api.client.get(EXTENSIONS, headers=a).json()["items"]
    assert [e["canDecide"] for e in items] == [False]
    assert items[0]["timeZone"] == action["timeZone"]
