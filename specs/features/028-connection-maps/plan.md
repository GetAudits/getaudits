# 028. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | No new tables. The new routes read inside the existing tenant transactions, with a cross-tenant test each |
| 3 Server-side access | Yes | Each service answers for its own records with its own rights check. The map joins the answers in the browser |
| 5 Activity log | Yes | Saving a workflow from the map uses the same route as the form |

## Parts

| Part | Where | What |
|---|---|---|
| Map | `web/packages/ui-parts`, export `./connection-map` | Columns of buttons, lines drawn from measured positions with `d3-shape`, the list version, the details panel. Loaded only by pages that use it |
| Tree positions | the same part | One column a level, with one open branch at a time; closed branches are not drawn |
| Workflow map | remote `workflows` | A second view of the editor. Both views edit one draft |
| Logic map | remote `forms` | Reads the builder's own model |
| Hierarchy chart | remote `configuration` | A view switch on the hierarchy page |
| Where it is used | remote `forms`; services `schedules`, `audits`, `workflows`, `notifications`, `actions` | One route in each service, `GET /api/<service>/checklist-uses/{checklist_id}`, with the records a person may see and the count of those they may not. One failed service leaves its column with a Try again button and does not hide the rest |

## Packages

`d3-shape` (ISC) in `ui-parts`, and its types `@types/d3-shape` for development.

## Order

The workflow map first, because it proves the shared part with no service change. Then logic, hierarchy, and "where it is used", which touches five services.

## Assumptions

| Assumption | Status |
|---|---|
| One d3 module, not jsPlumb | Decided on the evidence in research.md, open for review |
| No free drawing of lines | Decided, open for review |
