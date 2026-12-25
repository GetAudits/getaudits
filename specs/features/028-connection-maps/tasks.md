# 028. Tasks

Board: epic #496, feature #695, story #696 (US-028-01), tasks below. Wireframes: `checklist-connections`, `workflow-map`, `checklist-logic` and `hierarchy-chart` in the wireframes folder kept outside this repository.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | The shared map part, and the approval workflow as a map (#697) | FR-028-01 to 05, 07, 10; AC-028-01, 04, 07, 08 | `ui-parts`, remote `workflows` | A level changed on the map is in the form, by keyboard too | done |
| T2 | Question logic (#698) | FR-028-08; AC-028-05 | remote `forms` | An impossible question is marked with its reason | done |
| T3 | The hierarchy as a chart (#699) | FR-028-09; AC-028-06 | remote `configuration` | 2,000 places open within a second | done |
| T4 | Where a checklist is used (#700) | FR-028-06; AC-028-02, 03 | five services, remote `forms` | The map names every schedule, approval and report rule of a checklist, and nothing hidden | done |

## Implementation log

- 25-12-2026: spec, research, plan and tasks written, with four wireframes (constitution amendment 1).
- 25-12-2026: T1 to T4 built.
  - `d3-hierarchy` was not needed. The hierarchy chart shows one column a level and one open branch at a time, so the tree has no positions to work out. Only `d3-shape` is installed.
  - T4 has its own route in each service, `GET /api/<service>/checklist-uses/{checklist_id}`, instead of a `checklistId` filter on the lists. The lists leave out what a person may not see without saying so, and FR-028-06 needs the count of what is hidden.
  - The `actions` service was added to T4, because an assignee rule can name a checklist too.
