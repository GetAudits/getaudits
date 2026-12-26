# 027. Tasks

Board: epic #496, feature #689, story #690 (US-027-01), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Help, staff roles and staff routes (#691) | FR-027-01 to 13; AC-027-01 to 10 | platform migration 0023, `staff.py`, `routes/help.py`, `routes/staff.py` | The service tests pass, cross-tenant ones included | done |
| T2 | The pages, the menu and the banner (#692) | FR-027-01 to 12; AC-027-01, 03, 10 | `web/remotes/support`, host, `ui-parts` | The pages work on desktop and phone | done |
| T3 | Pipeline, settings, browser test and rollout (#693) | FR-027-05; AC-027-01, 03, 09, 10 | `ci.yml`, `rollback.yml`, Terraform, `help-staff.spec.ts` | On dev, the Owner of GetAudits' organisation opens the staff pages and another Owner does not | done |

## Implementation log

- 25-12-2026: spec, research, plan and tasks written with the code (constitution amendment 1).
- 25-12-2026, T1: `announcements` got forced row-level security with a staff-only write rule, although it belongs to no tenant.
- 25-12-2026, T2: the column chart moved from the Insights remote to `ui-parts`, because remotes never import each other.
- 26-12-2026, T3: checked on dev. The Owner of GetAudits' organisation signed in with a second step and opened the overview, customers, inbox and log; another organisation's Owner was refused on every staff page and staff read route.
