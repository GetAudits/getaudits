# 033. Tasks

Board: epic #496, feature #744, stories #745 (US-033-01), #746 (US-033-02) and #747 (US-033-03), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Platform makes the account when someone joins (#748) | FR-033-02, 07, 10, 11; FR-033-16, 17; AC-033-03, 06 to 08, 13, 15, 16 | platform migration, `joining.py`, `internal_app.py`, `identity.py`, `sign_up.py` | Each write is repeated in a test and makes one person; a failure after the account is made is recovered | done |
| T2 | The joining service (#749) | FR-033-01 to 03, 05 to 07, 09, 14; AC-033-01 to 10, 12, 14 | `services/joining` | Every state of an invitation is tested, with the cross-tenant test | done |
| T3 | Pipeline and infrastructure (#750) | plan, Infrastructure | `ci.yml`, `cd/`, `tools/`, `web/e2e/stack`, `deploy/terraform/dev` | CI builds and tests the module, and the plan deletes nothing | done |
| T4 | The pages someone opens from the email (#751) | FR-033-03, 04, 15, 16; AC-033-15 | `web/remotes/joining`, host route | A person joins from the link at phone and desktop width | done |
| T5 | Invite and follow up in a company (#752) | FR-033-05, 06, 08, 09, 15 | `web/remotes/joining`, `configuration` Users, host menu | Many are invited from a file, with a reason for each refusal | done |
| T6 | Staff invite companies and colleagues (#753) | FR-033-10, 11, 14, 15, 18; AC-033-10, 17 | `web/remotes/joining`, joining `routes/staff.py` | A company is made when its Owner accepts | done |
| T7 | Staff sign-in (#754) | FR-033-12, 13; AC-033-11 | platform `staff.py`, `second_step.py`, `sessions.py`, `routes/sign_in.py`; host | No staff route answers without a second step | done |
| T8 | Browser tests, rollout and runbook (#755) | all | `web/e2e`, `docs/runbook.md` | The three kinds of invitation work in a browser and on dev | done |

## Implementation log

- 26-12-2026, T1: the platform also answers the names an invitation shows (company, role, places, inviter), so the page and the email never trust names sent by a browser.
- 26-12-2026, T2: a used or withdrawn invitation keeps the hash of its last link in `used_hash`, so the page can say why it is over. Copying a link or sending again is checked as if that person sent the invitation themselves, because a link gives whoever holds it the access it offers. One organisation can send 500 invitation emails a day. The inviter is emailed when someone joins.
- 26-12-2026, T5: the Users form now only edits people. Inviting, and sending someone invited the old way a link, open the invitation pages. The older invite routes stay on the server. A new organisation's first visit offers the team page once, then get started.
- 26-12-2026, T7: the second step for staff is checked on every staff request, not only at sign-in, so a session made before this release cannot reach a staff page without one. A person who is not staff gets the wrong password answer at the staff sign-in, and their new session is ended.
- 26-12-2026, T8: the browser tests found that the platform's internal function read the API's settings (issuer, client and key address), which it is not given on AWS. It has its own smaller settings now (`InternalSettings`), with a test that names what it is given.
- 26-12-2026, T8: the one-time import of the first image repositories is removed from `ecr.tf`. They have been in the state since feature 013, and the import refused any service whose repository did not exist yet.
