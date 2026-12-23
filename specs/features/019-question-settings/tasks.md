# 019. Tasks

RPI phase 2 output. Follow in order; one pull request per task group; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #581, stories #582 to #585 (US-019-01 to 04), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Shared model fields; publish drops disabled questions and refuses conditions on them (#586) | FR-019-01, 02; AC-019-01, 02, 08 | `services/shared/.../checklist.py`, `services/forms` publish, tests, regenerated forms client | Old content validates with defaults; a published version has no disabled question; a condition on a disabled question is refused with both names | done |
| T2 | Submit event carries the new keys; actions raise on action required; notifications email on notify (#587) | FR-019-05, 06, 09; AC-019-04, 05 | `services/audits` (`submitted_data`), `services/actions` consumer, `services/notifications` notices and template, tests | A failed question with action required raises one action under a manual configuration; notify sends one email per person who has email on | done |
| T3 | Pictures: forms upload and read links, internal picture link, audits picture read, Terraform grant (#588) | FR-019-03, 04; BR-019-03 | `services/forms` routes and internal app, `services/audits` route, `deploy/terraform/dev/services.tf`, tests | Upload link only for an editor; read links only under the tenant prefix; cross-tenant test; `terraform validate` clean | to do |
| T4 | Builder: settings panel groups, row marks, Tag filter, Show disabled questions (#589) | FR-019-01, 07, 08; AC-019-06, 07 | `web/remotes/forms` settings panel, rows, toolbar, tests | Each new setting saves as it changes; disabled rows dimmed and marked "Off"; Tag filter narrows the canvas; the failed-answer hint shows | to do |
| T5 | Audit run shows the question picture (#590) | FR-019-04; AC-019-03 | `web/remotes/audits` run, tests | The picture shows with the question text as alt text, full size on request, "Picture not available" when the link fails | to do |
| T6 | End to end and docs (#591) | AC-019-01 to 08 | `web/e2e/tests`, README, handbook, `specs/screen-coverage.md` | Builder to run to email and action path passes end to end | to do |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
- 23-12-2026, T1 (#586): `_Question` gains `enabled`, `picture` (key, name, PNG, JPEG or WebP) and `tagIds` (up to 10); choice questions gain `notifyOnFail` (up to 10 users and 5 roles) and `actionRequired`, all with defaults so older content reads as before. `without_disabled` gives the version that is published; `validate_for_publish` checks that version and adds `condition_on_disabled`, naming both questions. Publishing keeps the disabled questions in a new draft (plan A2), so after such a publish the checklist shows draft changes, and the checklist counts follow the draft as they already did. The forms and copilot schemas, the field types fixture and the generated clients are regenerated; shared code raises every module that builds it.
- 23-12-2026, T2 (#587): each entry of the submitted event's `failed_questions` adds `answer` (the chosen labels), `action_required`, `notify_user_ids` and `notify_role_ids`. The actions consumer raises for questions marked action required when the applying configuration raises by hand, still routed by that configuration (the tenant default is made first, so one always applies). Notifications sends one `question_failed` notice per failed question to the users and role members it names, once per person; it is a system notification, so administrators can turn it off or limit its channels like the others (plan A6 named a template; a system notice was chosen so it follows the existing settings).
