# 005. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 005 Audits: start, run, score, evidence, submit and reopen |

## Inputs read

- Live portal mapping `screens/output-live/mapping/not-in-menu-start-audit.json`: title "Start A New Audit", description "Choose how to begin, set the details, then start. Your progress is kept while you work."; radio options "Start with Location: Set the company and location first, then choose the audit." and "Start with Checklist: Set the company and audit name first, then pick the location."; labels TEMPLATE NAME, COMPANY, LOCATIONS, DATE, AUDITOR (all required); actions Back to Home, Start Audit. APIs called: `/scg/platform/associations` (associations, business units, checklists, departments, locations, custom fields), `/scg/platform/users/{id}/sync`, `/scg/platform/entityrelations`, `/scg/platform/assignmentrules`, `/scg/audit/api/audits/reports`, `/scg/audit/api/audits/dashboard`, `/scg/schedule/api/v1/schedules/instances`.
- Live portal mapping `operations-audits-and-inspections-manage-reports.json` and `not-in-menu-audits.json`: title "Manage Reports", description "Perform audits and manage the reports."; search "Search report ref, company, checklist, location or auditor"; filters Report Ref, Company, Checklist, Version, Department, Location, Last Updated, Auditor, Status, Score; actions Archived Reports, Start Audit, Add filter, "Date: Last 30 days", "Sort: Recently Updated", Columns.
- Live `not-in-menu-audits-settings.json`: "Settings Coming Soon".
- Live dashboard API shape (key names only): `auditsSummary` (total, growth, completed, inProgress, missed, scheduled), `scoreSummary` (average, growth, above90, between70And89, below70, notAudited), `scoreTrend`, `checklistScores`, `locationsNeedingAttention`, `topFailures`.
- Demo portal flow `screens/output-demo/flows/start-audit.json`: two modes ("Start with Checklist" shown first in the demo); checklist picker with "Search checklists", filter chips, options grouped by department, each with its version ("v2"); locations grouped by company with their codes; per-checklist extra setup fields (a required picker on one checklist); after Start the audit opens on its first page with headings per section, a "Search sections" field and "Back to setup".
- Demo mapping `operations-audits-and-inspections-manage-reports.json`: columns Report no., Company, Checklist, Version, Department, Location, Date, Last updated, Auditor, Status, Score, Rating; filters add Date, Rating, Tasks, Photos, Documents, Approver, Rejection Reason, Tags and custom field names; actions Export, All reports, Add view, row menu.
- Demo `start-audit.json` mapping: fields "How do you want to start?", Checklist name, Company, Location, Date, and a checklist setup field.
- Older admin recording `manage-reports*.json`: tabs Reports and Archive/Delete; Company and Dates filters with Today and Last 30 days; Add Filter fields Reference Number, Report Name, Location, Location Tags, Status, Submitted by, Score; Export data; paging. `route-groupaudit*.json` (Name, Sub Title, Company, Checklist, To Email, Cc Email), `route-personseen*.json`, `route-audittrail*.json` (Timestamp, User Name, Action Type, Description, IP Address, Status).
- This repository: 003 `services/forms/src/getaudits_forms/content.py` (content model, `walk`, `validate_for_publish`, `max_score`, `score`, condition visibility), 003 spec BR-003-04 (scoring), 004 `events.py` (`apply_audit_event`, kinds started, submitted, reopened, idempotent), 004 plan A11, 002 associations (`routes/associations.py`), 002 custom fields, ADR-002 rule 2, ADR-005, `features.py` (no `feat:audits` row yet; coming-soon rows for audit types, message templates, distribution list, reports).

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | Which fields does starting an audit need? | Mode, checklist (template), company, location, date, auditor, plus setup fields from associations. | live and demo start screens above | High |
| R2 | What does the audits list show? | Report number, company, checklist, version, department, location, date, last updated, auditor, status, score, rating; search over number, company, checklist, location, auditor; default last 30 days. | live and demo manage reports | High |
| R3 | What statuses exist? | The live dashboard counts completed, in progress, missed and scheduled; missed and scheduled belong to occurrences (004). An audit is in progress or completed (submitted); archive is the separate Archived toggle. | live dashboard shape; admin Archive/Delete tab | High |
| R4 | How are scores banded? | The dashboard counts above 90, 70 to 89, below 70 and not audited; the list's Rating column uses bands. | live dashboard `scoreSummary` keys | Medium (band names are ours) |
| R5 | Where do setup fields come from? | The live start screen loads associations with custom fields, checklists and locations; one demo checklist adds a required picker before Start. Custom fields attached by associations fit that shape. | live API calls on the start screen; demo flow | Medium |
| R6 | Can the audits service use the existing scoring? | Yes: `content.py` already scores answers keyed by question id (option ids for choices, numbers for numeric) with conditions and N/A. It must move to `services/shared` so forms and audits use one copy. | `content.py` | High |
| R7 | How do services exchange events without call chains? | ADR-002 rule 2 names an outbox and a queue; 004 left `apply_audit_event` for the consumer 005 adds. No outbox exists yet. | ADR-002; 004 plan A11; repository search | High |
| R8 | What AWS services suit the queue? | Amazon SNS topic with Amazon SQS queues per consuming service (subscription filter policies on the event kind), a dead-letter queue per queue, Lambda SQS event sources with partial batch responses. SQS standard queues deliver at least once, so consumers record processed event ids. | AWS documentation for SNS filter policies, SQS dead-letter queues and Lambda SQS event sources (from prior knowledge; recheck when writing the infra task) | High |
| R9 | How to upload photos without passing files through the API function? | S3 presigned POST with conditions on key, content type and a content length range; the API then checks the first bytes of the stored object (signature by content) before accepting it. Lambda request bodies are limited (6 MB synchronous payload), so files must not pass through the API. | AWS documentation for S3 presigned POST policy conditions and Lambda payload limits (prior knowledge; recheck in the infra task) | High |
| R10 | How to keep work offline in the browser without a new package? | IndexedDB (built into browsers) for answers and photo blobs; `online` and `offline` events and failed requests for connection state; `beforeunload` to warn while changes wait. | MDN documentation for IndexedDB and `navigator.onLine` (prior knowledge) | High |
| R11 | How are file types told apart by content? | Magic bytes: JPEG `FF D8 FF`, PNG `89 50 4E 47 0D 0A 1A 0A`, WebP `RIFF....WEBP`, HEIC `....ftypheic` (and `heix`, `mif1`), PDF `%PDF-`. | File format specifications (prior knowledge) | High |
| R12 | Packages needed? | `boto3` (already approved, 002 A1) in `services/shared` and `services/audits` for SQS, SNS and S3; no new web packages. | 002 plan A1 | High |

## Not found in the recordings

- The question-by-question audit run screen beyond page headings and "Search sections" (the old product ran audits in its mobile app). The run screen follows the 003 field types and the recorded start flow.
- Steps after submit (report document, distribution), which feature 006 covers.
