# 015. Tasks

RPI phase 2 output. Follow in order; one pull request per task; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #520, stories #521 to #523 (US-015-01 to 03), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Audits internal operation `my_drafts` (#524) | FR-015-07; AC-015-05 | `services/audits/src/getaudits_audits/internal_app.py`, its tests | Returns the caller's in-progress, not archived audits newest change first, reopened ones included; refuses bad args; another tenant's audits never show | done |
| T2 | Analytics `GET /brief` (#525) | FR-015-03 to 07; AC-015-02 to 06 | `services/analytics/src/getaudits_analytics/routes/brief.py`, `app.py`, tests, OpenAPI snapshot | AC-015-02 to 06 pass in service tests; OpenAPI snapshot updated | done |
| T3 | Brief screen in the analytics remote (#526) | FR-015-02 to 06; AC-015-02, 04, 06 | `web/remotes/analytics/src/brief`, `App.tsx`, generated client, tests | Remote tests for the three lists, the empty Brief, an unavailable source and the greeting pass | done |
| T4 | Host landing on the Brief (#527) | FR-015-01; AC-015-01 | `web/host/src/shell/pages.tsx`, host tests | AC-015-01 passes in host tests; host within 184 KB | todo |
| T5 | The Statement: report PDF restyle (#528) | FR-015-08 to 10; AC-015-07 | `services/reports/src/getaudits_reports/pdf.py`, `tests/test_pdf.py` | AC-015-07 passes; existing PDF tests pass | todo |
| T6 | Brief in the e2e and visual suites; README and handbook (#529) | AC-015-01, 08 | `web/e2e/tests`, `README.md`, handbook | Landing e2e passes; Brief in the visual suite in light, dark and phone views with no serious axe issue | todo |

## Implementation log

- T1 (23-12-2026): `my_drafts` added to the audits internal function, one query with the full count as a window total, using the existing `audits_auditor` index. Tests: listed and ordered (reopened included; submitted, archived, another user's and another tenant's left out), limit and total, five bad-argument refusals. Audits suite 173 passed. Audits service 0.1.0 to 0.1.1. No deviation.
- T2 (23-12-2026): `GET /analytics/v1/brief` in `routes/brief.py`, a `BriefReader` that extends the home's `Reader` (scores, counts, lowest location) with the actions list and full count in one query, the audits `my_drafts` call and the schedules `upcoming` call (limit 50, first 5 shown, count of all). The test app gains an audits fake. Tests: AC-015-02 to 06, five and the full count, scope, 403 without analytics view (8). Analytics suite 204 passed; OpenAPI schema re-exported, additions only. Analytics service 0.1.0 to 0.1.1; the analytics remote's generated client is rebuilt from the new schema (tsc clean, 67 remote tests pass), remote 1.0.11 to 1.0.12, because the version check counts the schema as part of the remote. Deviation: plan A7, `canStartAudits` dropped from the response; the remote checks the create permission it already has (plan.md updated).
- T3 (23-12-2026): `src/brief/BriefPage.tsx`, lazy route `brief`. Header greets by part of day with the first name and today's date; "Needs you" holds Your actions, Audits to finish and Audits due as labelled lists of 44 px rows, each with "See all N" when the total is higher (to `/actions/mine`, `/audits` and `/schedules`; the audits list reads no filters from the address, so drafts open the plain list); "The position" shows the `Instrument` and one sentence, or says no audits were completed; one quiet line names unreachable services; `EmptyState` with "Start an audit" only with `audit:portal:create` (plan A7). Styles use tokens only. Tests: greeting boundaries, AC-015-02 (with axe), the position, See all, AC-015-04, AC-015-06 with and without the permission, no score (8). Remote suite 75 passed; tsc, eslint clean; build within the remote budget. Remote 1.0.12 to 1.0.13.
