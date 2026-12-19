# Delivery plan to 25-12-2026

Written 19-12-2026 at the product owner's request: complete GetAudits by 25-12-2026. Approval gates are removed for this push (constitution amendment 1): each feature's spec, research, plan and tasks are written together, merge automatically when CI is green, and implementation starts at once. Every pull request merges automatically when its checks pass.

## Where we are on 20-12-2026

| Feature | State |
|---|---|
| 001 Foundation | Done and merged (host, UI kit, platform service, CI, CDK stacks). AWS deploy not yet run (product owner steps, issues #50 to #57). |
| 002 Configuration | Done: all three groups (T1 to T20) merged, including associations, department checklists and checklist data access. |
| 003 Forms | Done: T1 to T18 merged (forms service, template builder, access grants, end to end). |
| 004 Schedules | Done: T1 to T16 merged (schedules service, daily extension, screens, import, end to end). |
| 005 Audits | Spec, research, plan and tasks (T1 to T19, board #155) merged by this change; implementation next. 005 also builds the outbox, relay and queue between services (ADR-002 rule 2). |
| 006 to 009 | Not started. |

Pace so far: about 10 to 12 tasks a day, each with tests first, the full suites and a merged pull request.

## Honest scope for six days

The remaining work is roughly 100 or more tasks. At the current pace six days covers about 60 to 70. Finishing every recorded screen by 25-12-2026 is not realistic without cutting quality (tests, tenant isolation, size budgets), which the constitution does not allow. The plan therefore runs in tiers:

| Tier | Features | Target |
|---|---|---|
| Must (release 1) | 002 rest, 003 Forms, 004 Schedules, 005 Audits, 006 Reports, actions and notifications: the full loop from set up to a closed action | 25-12-2026 |
| Should | 007 Analytics and dashboards, 008 Get started and template library | after 25-12-2026 (about 3 days) |
| Could | 009 Demo-only modules (workflow and approvals, governance, billing, media gallery, management view) | after 007 and 008 (about 3 to 4 days) |

Production-ready only (product owner, 19-12-2026): no demo, placeholder or read-only stand-in screens. When the date and quality conflict, quality stays and the feature moves to the next tier. Every recorded screen is tracked in [screen-coverage.md](screen-coverage.md); a feature is done only when every row it owns is Built.

## Day by day

| Day | Work | Done when |
|---|---|---|
| Fri 19-12 | Auto-merge without approval (this change). 002 T12 migrations (tags, departments, custom fields), T13 tags. | merged, CI green |
| Sat 20-12 | 002 T14 departments, T15 custom fields, T16 hierarchy, T10b, T17 end-to-end, T18 docs. 003 spec, research, plan and tasks in one pull request. | 002 group 2 merged; 003 documents merged |
| Sun 21-12 | 003 Forms: checklist model and API, form builder (sections, question types, scoring, logic), versions and publish. Then 002 group 3 (T19, T20: associations, department checklists, checklist data access). | 003 and 002 merged |
| Mon 22-12 | 004 Schedules: documents, then recurrence rules in each location's time zone, assignment, due and overdue, skip rules. | 004 merged |
| Tue 23-12 | 005 Audits: documents, then start, answer, score, photos and evidence, save offline-safe drafts, submit and reopen with the activity log. | 005 merged |
| Wed 24-12 | 006 Reports, actions and notifications: documents, then the audit report (PDF), corrective actions with owners, due dates and evidence to closure, email and in-app notifications. | 006 merged |
| Thu 25-12 | Release candidate: end-to-end tests across the whole loop, size and accessibility checks, README and runbook, list of open questions for the product owner. Module release tags are the product owner's. | all Must features merged, full suites green |

Each feature keeps the same rules: test first, forced row-level security with a cross-tenant test for every tenant table, entitlement on the server, activity log on every change, OpenAPI contract and generated client, remote within its size budget.

## What only the product owner can do (on the critical path for a live release)

1. Decide region, domain, AWS account and deploy role (issue #50), then bootstrap and deploy the base and platform stacks (#51, #52). Without these, release 1 runs locally and in CI only.
2. Email sending for invitations and notifications: Cognito sends invitations; 006 notifications need a sending service (SES) set up in the chosen account.
3. Optional: `AUTOMERGE_TOKEN` secret, so the workflows on `main` also run after each automatic merge; a Claude key secret to turn the review bot on.
4. Review the open questions each feature lists (each took the recommended option) and raise changes as new tasks.

## Risks

| Risk | Effect | Handling |
|---|---|---|
| Scope larger than the recordings suggest (form builder logic, offline audits) | Must tier slips past 25-12 | Build each screen fully, in coverage order; unfinished screens stay Planned in screen-coverage.md rather than shipping half done |
| A recorded screen with no feature | Missed in delivery | screen-coverage.md lists every recorded screen; seven unassigned screens were placed on 19-12-2026 |
| No AWS account by 24-12 | Nothing live on 25-12 | Release candidate verified locally and in CI; deploy is a product owner step afterwards |
| PDF reports and email need packages not yet in a plan | Blocks 006 | Name them in 006's plan (auto-approved by merge) |
| Host first-load budget is tight (176 of 180 KB) | Size check fails as modules grow | Keep modules lazy; trim the host or raise the budget as a recorded decision |
| No human review before merge | Defects reach `main` | Tests first, full suites and CI on every pull request; the review bot catches more once its key is set |

This plan is a working estimate, not a commitment of record; it is updated daily in this file.
