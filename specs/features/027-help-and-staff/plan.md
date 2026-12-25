# 027. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | New tables have forced row-level security and cross-tenant tests. Three narrow functions list across customers and check the caller again in the database. `announcements` belongs to no tenant: all may read, only a tenant with staff may write |
| 3 Server-side access | Yes | Every staff route starts with the same check and answers 404 to others |
| 4 Nothing deleted | Yes | Requests close, announcements end, team members are switched off |
| 5 Activity log | Yes | Staff log, and the customer's own log for each change to them |

## Parts

| Part | Where | What |
|---|---|---|
| Data | platform migration 0023 | `help_requests`, `help_messages`, `staff_members`, `staff_log`, `staff_notes`, `announcements`; functions `staff_customers`, `staff_requests`, `staff_find_person` |
| Rules | `staff.py` | Roles, the staff check, work on one customer, the staff log |
| API | `routes/help.py`, `routes/staff.py`, `routes/me.py` | Help, staff pages, `feat:staff` and announcements in `/me` |
| Pages | `web/remotes/support` | Help, and Overview, Customers, Inbox, People, Announcements, Team, Log |
| Shared chart | `web/packages/ui-parts` | The column chart moves here from Insights, so both can use it |
| Host | `areas.ts`, `HostShell.tsx`, `News.tsx` | Help under Today, the Staff area, the Help link, the banner |
| Pipeline | `ci.yml`, `rollback.yml`, `ci_changes.py` | Build, test, deploy and roll back the new remote |
| Settings | `deploy/terraform/dev` | `staff_tenant` names GetAudits' own organisation on a stage; its value stays out of the repository |

## Rollout

The pages deploy with nobody as staff. Setting `staff_tenant` and applying switches them on for the Owner of that organisation. Emptying it switches them off.

No new packages.

## Assumptions

| Assumption | Status |
|---|---|
| Staff are one organisation's people, not a separate sign-in | Decided, open for review |
| Three roles are enough | Decided, open for review |
