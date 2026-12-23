# 015. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md (23-12-2026); 014 spec (Out of scope) and plan (A7); constitution.md (Articles 2, 3, 8, 11).
- Code: `services/analytics/src/getaudits_analytics/routes/home.py` (`Reader`, `previous`, `upcoming`, `my_actions`), `access.py`, `filters.py` (`today_for`, `DEFAULT_DAYS`), `internal.py`, `settings.py`, `consumer_app.py`, `facts.py`; `services/analytics/migrations/versions/0001_analytics_schema.py`; `services/audits/src/getaudits_audits/internal_app.py`, `routes/audits.py`, `migrations/versions/0001_audits_schema.py`; `services/schedules/src/getaudits_schedules/internal_app.py` (`upcoming`); `services/reports/src/getaudits_reports/pdf.py`, `routes/summary.py`; `web/host/src/shell/pages.tsx`; `web/remotes/analytics/src/App.tsx`, `home/panels.tsx`; `web/remotes/actions/src/App.tsx`.

## Questions to answer

| # | Question | Answer | Source |
|---|---|---|---|
| R1 | Does analytics already have what the Brief needs? | Mostly. `Reader.my_actions` returns the caller's open actions overdue first from `action_facts`; `Reader.upcoming` calls the schedules `upcoming` operation (next 7 days) and records `schedules` as unavailable when it fails; `Reader.score` and `Reader.grouped` give the average and the lowest locations for any period in the caller's scope. | `routes/home.py` |
| R2 | Can drafts come from `audit_facts`? | No. The consumer removes a fact on `audit.reopened` (`facts.remove_audit`), so a reopened audit has no fact row and would be missing. The audits service owns the truth: `audits.audits` with `status = 1` (in progress), `auditor_id`, `updated_at`, `reopened_count`, indexed on `(tenant_id, auditor_id)`. | `consumer_app.py` lines 44 to 57; audits migration 0001 |
| R3 | Can analytics call the audits service? | Yes. Analytics settings already have `audits_function` and `audits_invoke_url`, used by the backfill (`submitted_ids`); the audits internal function lists analytics as an allowed caller. No IAM or Terraform change. | `analytics/settings.py`; `audits/internal_app.py` docstring |
| R4 | Where should the user land? | `HomePage` in the host sends a user who must get started to `/forms/get-started` once per session, otherwise to the first menu item. Adding "the analytics item, when present, at `/brief`" is a few lines; the host is at 183.0 of 184 KB. | `web/host/src/shell/pages.tsx` |
| R5 | What links exist for the lists? | `/actions/{id}` and `/actions/mine` (actions remote); `/audits/{id}` continues an audit; `/audits/start?occurrence=&locationId=&checklistId=` starts a due one (used by the home panel). | `actions/src/App.tsx` line 134; `analytics/src/home/panels.tsx` lines 64 to 108 |
| R6 | How is the PDF drawn? | `reportlab` 5.1.3 platypus: `SimpleDocTemplate`, `Paragraph` styles from the sample sheet, constants `GRID #c8ccd2`, `HEAD_FILL #eef0f3`, `FAILED #b3261e`, bars `#3b6fb6`, footer in Helvetica 7.5. `render_tables` draws the audit and action summaries. Fonts are the PDF base fonts (Helvetica), so nothing is embedded. | `reports/pdf.py`; `reports/pyproject.toml` |
| R7 | Can the PDF use Inter and Newsreader? | Only as TrueType files registered with `pdfmetrics.registerFont(TTFont(...))`; the 014 packages ship WOFF2, which reportlab does not read. Shipping TTF files is a new asset in the function package; deferred (spec open question 2). | installed `reportlab` 5.1.3: `reportlab/pdfbase/ttfonts.py` defines `TTFont` and has no WOFF reader (checked 23-12-2026) |
| R8 | Do the PDF colours read well? | Dark slate `#0F172A` on white and white on navy `#0B1F3A` are well above 4.5:1 (014 research, contrast table); red `#b3261e` on white is 6.5:1 by the kit's formula. | 014 research; `ui-kit/src/theme/contrast.ts` |
| R9 | Can the PDF draw the ring? | Yes: `reportlab.graphics.shapes` has `Circle` and `Wedge`; a `Drawing` is a flowable. | installed `reportlab` 5.1.3: `reportlab/graphics/shapes.py` (`Circle`, `Wedge`, `Drawing`) |

## Compliance rules touched

| Rule | How |
|---|---|
| Article 2, tenants never see each other | `my_drafts` runs in the caller's tenant as `audits_app` (RLS); the Brief's own reads use the analytics tenant transaction; a cross-tenant test covers both |
| Article 3, entitlement on the server | `GET /brief` requires analytics view; each list follows the grants in BR-015-01 |
| Article 8, report, never certify | FR-015-09 wording and AC-015-07 test |

## Existing code and reuse

`Reader` (home) is reused as is for actions, upcoming and scores; the Brief adds one call to audits. The remote reuses `Instrument`, `EmptyState`, `Skeleton`, `PageHeader`, `DateTimeText` from the kit. The PDF keeps its structure; only styles, the header band, the ring and the footer change.
