# 015. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

The Brief is built where its data already meets: the analytics service. A new `GET /brief` reuses the home page's `Reader` for the caller's actions, upcoming audits and scores, and asks the audits service for the caller's drafts through one new internal operation, because analytics forgets an audit when it is reopened (research R2). The analytics remote draws it at `/analytics/brief`, and the host sends users with analytics access there on landing. The report PDF keeps its structure and changes its look: brand colours, a navy title band, a score ring, and a page footer.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Yes | `my_drafts` under RLS as `audits_app`; analytics reads in its tenant transaction; cross-tenant tests in T1 and T2 |
| 3 Entitlement on the server | Yes | `GET /brief` requires analytics view; lists follow BR-015-01 on the server |
| 4 A submitted audit is evidence | Not touched | Read only |
| 5 Every change is logged | Not touched | Read only |
| 6 Field first | Yes | The Brief is a single column on a phone; each row is a 44 px target |
| 7 Times exact and local | Yes | Due and changed times shown in the location's time zone with `DateTimeText`; the PDF submit time likewise |
| 8 Report, never certify | Yes | FR-015-09 wording and AC-015-07 |
| 9 AI drafts, people decide | Not touched | |
| 10 Personal data minimised | Yes | Only the caller's own items; the first name comes from the session already held |
| 11 Boundaries of the build | Yes | Analytics calls audits through the internal function it already uses; the remote calls only its own service |
| 12 Accessible basics | Yes | Headings per part, lists as lists, axe in the 014 suite |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | The analytics service builds the Brief; no new service or table (R1, R3) | Decided |
| A2 | Drafts come from the audits internal operation `my_drafts`, not `audit_facts` (R2) | Decided |
| A3 | Each list returns at most 5 items and the full count; the screen links to the full list when the count is higher | Decided |
| A4 | The position covers the last 30 days ending `today_for(ctx)` and the 30 days before, using `Reader.score`, `Reader.counts` and `Reader.grouped` with no other filter | Decided |
| A5 | Landing: when the menu has the analytics item, `HomePage` goes to its path plus `/brief`; get started (008) still comes first. The host must stay within 184 KB | Decided |
| A6 | The PDF keeps the built-in Helvetica family (R7) | Decided |
| A7 | "Start an audit" shows when the user may create audits: the remote checks `useCan("audit:portal:create")` against the entitlement the host already gives it. Changed in T2 from a `canStartAudits` field, which would have needed the audits row in the analytics grant | Decided |

## API

`GET /analytics/v1/brief` (analytics view), response `BriefOut`:

| Field | Type | Notes |
|---|---|---|
| `period`, `previousPeriod` | `{dateFrom, dateTo}` | A4 |
| `actions` | `{items: MyAction[], total}` or null | null without action view; items as the home's `myActions` |
| `drafts` | `{items: Draft[], total}` or null | null when the audits service cannot be reached; `Draft`: `auditId`, `reportNo`, `locationName`, `checklistName`, `timeZone`, `startedAt`, `updatedAt`, `reopened` |
| `upcoming` | `{items: UpcomingAudit[], total}` or null | null without schedule view or when schedules cannot be reached; `total` is the schedules `upcoming` operation's own count of every match, not the length of a capped list |
| `position` | `{averageScore, previousAverage, change, completed, attention}` | `attention`: the home's `LocationScore` or null |
| `unavailable` | string[] | service names (`audits`, `schedules`), as on the home |

Internal `my_drafts` (audits): args `user_id` (32 hex), `limit` 1 to 50; answers `{items, total}`; refuses `invalid_request` otherwise.

## Screens and parts

`web/remotes/analytics/src/brief/BriefPage.tsx`: `PageHeader` with the greeting and the date; "Needs you" as up to three titled lists (actions, drafts, due) built from kit rows, each with "See all" when `total` is above the items shown; "The position" with `Instrument`, one sentence and a link to the analytics home; `EmptyState` for FR-015-05; one quiet line per unavailable service; `Skeleton` while loading. Layout (FR-015-11, added in T6): the Brief is a CSS container; at 48rem and wider the position sits in a second column (at least 16rem), below that it follows the lists; row links wrap long names. The visual suite shoots it on a phone (390 px) and a tablet (820 px) after the phone audit run, so a real unfinished audit shows as a row.

## Outputs

`services/reports/src/getaudits_reports/pdf.py`: palette constants (navy `#0B1F3A`, slate `#0F172A`, muted `#475569`, hairline `#CBD5E1`, header fill `#F1F5F9`, blue `#2563EB`, failed `#B3261E`); a title band drawn on the first page; a `Ring` flowable (`Drawing` with a `Wedge` over a `Circle`); "Submitted and recorded" line; footer with title, report number and "Page N of M" (a two-pass canvas that knows the page count).

## Packages

None.

## Versions

Raise the patch version of: audits service (T1), analytics service (T2), analytics remote (T3), host (T4), reports service (T5).

## Risks

| Risk | Mitigation |
|---|---|
| Host over its 184 KB budget | The landing change is a few lines; T4 runs the size check |
| A slow source slows the Brief | Each internal call already fails fast to `unavailable`; the Brief never waits on a failed source twice |
| PDF tests read text from a PDF | Use the existing `test_pdf.py` helpers that extract text |
