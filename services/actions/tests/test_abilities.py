"""What the caller may do with one action, for the action page (006 T13; FR-006-17).

`GET /actions/{id}/abilities` answers with the same rules the work, review, reopen, archive and
extension routes apply (BR-006-03), plus the configuration's evidence and resolution
requirements, so the page shows only the buttons that will work.
"""

from getaudits_actions.access import APPROVE_EXTENSION, ARCHIVE, REOPEN, REVIEW, VIEW

from .test_lifecycle import ACTIONS, post, raised, reviewer, submitted, worker


def abilities(api, action, headers):
    r = api.client.get(f"{ACTIONS}/{action['id']}/abilities", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_assignee_on_an_open_action(api, tenant, platform):
    action, _, person = raised(
        api,
        tenant,
        platform,
        settings={"evidenceRequirements": ["photo"], "resolutionRequirements": ["root_cause"]},
    )
    out = abilities(api, action, worker(api, tenant, person))
    assert out["work"] and out["start"] and out["submit"]
    assert out["requestExtension"]
    assert not (out["review"] or out["reopen"] or out["archive"] or out["restore"])
    assert out["evidenceRequirements"] == ["photo"]
    assert out["resolutionRequirements"] == ["root_cause"]
    r = post(api, f"{action['id']}/start", worker(api, tenant, person))
    assert r.status_code == 200
    out = abilities(api, action, worker(api, tenant, person))
    assert not out["start"] and out["work"]


def test_reviewer_on_a_submitted_action_but_not_the_submitter(api, tenant, platform):
    action, person = submitted(api, tenant, platform)
    out = abilities(api, action, reviewer(api, tenant))
    assert out["review"] and not out["work"] and not out["submit"]
    mine = abilities(api, action, worker(api, tenant, person, (VIEW, "action:portal:edit", REVIEW)))
    assert not mine["review"]


def test_reopen_follows_the_configuration(api, tenant, platform):
    action, _ = submitted(api, tenant, platform)
    rev = reviewer(
        api, tenant, (VIEW, "action:portal:edit", "action:portal:others", REVIEW, REOPEN)
    )
    assert post(api, f"{action['id']}/close", rev).status_code == 200
    assert abilities(api, action, rev)["reopen"]
    assert not abilities(api, action, reviewer(api, tenant))["reopen"]

    off, _ = submitted(api, tenant, platform, settings={"allowReopen": False})
    assert post(api, f"{off['id']}/close", rev).status_code == 200
    assert not abilities(api, off, rev)["reopen"]


def test_archive_restore_and_extension_decisions(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    boss = api.as_user(tenant, (VIEW, "action:portal:others", ARCHIVE, APPROVE_EXTENSION))
    out = abilities(api, action, boss)
    assert out["archive"] and not out["restore"] and out["decideExtensions"]
    assert post(api, f"{action['id']}/archive", boss, {"reason": "Duplicate"}).status_code == 200
    out = abilities(api, action, boss)
    assert out["restore"] and not out["archive"]
    # Archived actions are read only, even for their assignee.
    assert not abilities(api, action, worker(api, tenant, person))["work"]


def test_one_pending_request_and_no_due_date_stop_new_requests(api, tenant, platform):
    action, _, person = raised(api, tenant, platform)
    h = worker(api, tenant, person)
    later = "2099-01-01T09:00:00Z"
    r = api.client.post(
        f"{ACTIONS}/{action['id']}/extensions",
        json={"requestedDueAt": later, "reason": "Parts on order"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    assert not abilities(api, action, h)["requestExtension"]
    assert abilities(api, action, h)["pendingExtension"]


def test_someone_who_cannot_see_the_action_gets_404(api, tenant, platform):
    action, _, _ = raised(api, tenant, platform)
    stranger = api.as_user(tenant, (VIEW,), user_id="4" * 32, name="Sam Stranger")
    r = api.client.get(f"{ACTIONS}/{action['id']}/abilities", headers=stranger)
    assert r.status_code == 404
