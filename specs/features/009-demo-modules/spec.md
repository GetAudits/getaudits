# 009. Demo-only modules

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed in Decisions for the product owner's later review |
| Phase | 5 |
| Depends on | 001 to 006; 007 (analytics service and remote, for the management view and configuration health) |
| Business spec | [product.md](../../product.md) epic E06 (workflow and approvals, governance, billing, media gallery, management view). Recorded screens: demo portal `screens/output-demo/mapping/` Workflows (columns Workflow, Company, Locations, Checklists, Submitted by, Approver chain, Pending; tabs Audit workflows and Action workflows; Archived workflows; Add Audit Workflow; filters include Conditions and Signature), Pending approvals (columns Type, Reference, Company, Location, Submitted by, Workflow, Current level, Waiting on, Waiting; tabs All, Audits, Actions; filters Workflow, Current level, Due status, Approver), Media gallery (search by file name, question or tag; filters Source, Date, Reference number, Company, Location, Checklist, Department, Question, Question tag, Captured or uploaded by, Failed questions only, Has comments, Action status, Stage; Media and Media reports; All, Photos, Videos, Documents; card and list views; thumbnail sizes; newest first), Billing and subscriptions (columns Invoice, Date, Description, Amount, Status; Change plan, Add more licences, Add payment method, Add billing address, Export all, Download), Governance (sign-in methods email and password, mobile and one-time code, mobile and PIN; password expiry, failed attempts, lock time, single sign-on; capture location at start and at completion, stamp camera photos, use gallery photo details; date format; levels 75, 85, 95 percent and Off, Optional and Required, Standard and Strict; Reset to defaults), Management view (columns Manager, Region, Audits, Avg score, Overdue, Repeat failures, Satisfaction; tabs Management, Contracts, Benchmarking and compliance, AI insights), and the coming soon pages Automations, Tasks and actions Schedules (task rounds with frequency, assignees, task configuration), API and webhooks (keys: Name, Created, Last used, Status; webhooks: URL, Events, Status, Last delivery; Copy, Send test), Configuration health (Re-run check, fix links); the admin recording (audit workflow and action plan workflow lists with Create and export, approver and follow up approver pages, gallery with filters including Answer Pattern, Score Range and Auditor, payments and plans with Manage, Add More Licences, View Invoice, Contact Support, monthly and yearly, plan comparison, Group Audit list and add, Person Seen list and add, tenant audit trail). |
| Rules used | none |
| Remote / service | Group 1: web/remotes/workflows, services/workflows (new); services/audits and services/actions (approval state). Group 2: web/remotes/media, services/media (new); services/audits and services/actions (media events). Group 3: services/analytics and web/remotes/analytics (management view, configuration health). Group 4: services/platform, web/remotes/configuration, services/audits, web/remotes/audits (governance, audit trail). Group 5: services/platform, web/remotes/configuration (billing). Group 6: services/audits, web/remotes/audits (person seen, group audits). Group 7: services/actions, web/remotes/actions (action schedules); services/notifications, web/remotes/notifications (webhooks). |

## Why

These modules were shown in the demo and the older admin portal and the product owner put every recorded screen in scope. They are what larger customers ask for after the core loop works: a second pair of eyes before results count (approvals), one place for all evidence (gallery), a view for directors (management view), control of how audits capture proof and who may sign in (governance), clarity on plan and licences (billing), people and group audits from the older portal, recurring task rounds, and a way to connect other systems (webhooks).

## Users and goals

| Persona | Goal |
|---|---|
| Quality director (Full) | Require approval of audits and action closures above or below set conditions; see managers and regions compared |
| Approver (Full) | See what waits for them, approve or reject with a comment and a signature when required |
| Manager (Full or Lite) | Find any photo, video or document from audits and actions; make a photo report |
| Owner or administrator | Set capture rules and date format; read the audit trail; see plan and licences, ask for more; connect webhooks |
| Auditor | Record the person seen during an audit; run a group of checklists in one visit |
| Action assignee | Receive recurring task rounds as actions |

## User stories

- **US-009-01** As a director, I want workflows that send matching audits and action closures through one or more approval levels, so that results count only after review.
- **US-009-02** As an approver, I want a pending approvals list with how long each has waited, and to approve or reject with a comment and, when required, my signature, so that I can clear my queue.
- **US-009-03** As a manager, I want a media gallery of every photo, video and document from audits and actions with rich filters, so that I can find evidence fast.
- **US-009-04** As a manager, I want to make a media report (a PDF of chosen media with their question and audit), so that I can share evidence.
- **US-009-05** As a director, I want a management view comparing managers, regions and contractors, so that I can see who needs support.
- **US-009-06** As an administrator, I want a configuration health check that lists gaps with links to fix them, so that nothing silently fails.
- **US-009-07** As an administrator, I want governance settings for location capture, photo stamping, gallery photo use and date format, so that evidence is trustworthy and dates read correctly.
- **US-009-08** As an administrator, I want a tenant wide audit trail of who changed what, so that I can answer questions about changes.
- **US-009-09** As an owner, I want to see my plan, licences used and limits, and ask for a change, so that I can grow.
- **US-009-10** As an administrator, I want a list of people seen that auditors can pick in an audit, so that observations are linked to a person.
- **US-009-11** As an auditor, I want to start a group audit that runs several checklists in one visit, so that I do not start each one.
- **US-009-12** As a manager, I want action schedules that create task actions on a repeating pattern, so that routine work is tracked like findings.
- **US-009-13** As an administrator, I want webhooks that send chosen events to our systems, signed and retried, with a test button and a delivery log, so that we can connect other tools.

## Functional requirements

### Group 1: workflow and approvals

- **FR-009-01** Workflows list (tabs Audit workflows and Action workflows, Archived workflows, search, filters, columns per the recording) with Add workflow, Edit, Archive and Restore.
- **FR-009-02** A workflow has: name, kind (audit or action), scope (companies, locations, checklists, departments; empty means all), conditions (any of: score below a value, any failed answer, action priority in a set, action type in a set; all must hold), and an approver chain of 1 to 5 levels. Each level names approvers (users, roles, or the submitter's manager from the 002 people hierarchy), how many must approve (one or all), a due time in hours, and whether a signature is required.
- **FR-009-03** When an audit is submitted (005) or an action is submitted for review (006) and an active workflow of that kind matches, an approval starts at level 1. The most specific matching workflow wins (checklist and location, then checklist, then location, then all); ties go to the most recently updated.
- **FR-009-04** While an approval is pending, the audit shows "Pending approval" and does not count in analytics scores (007 settings decide whether it counts as in progress); the action stays submitted and its normal reviewer cannot close it.
- **FR-009-05** Pending approvals list (tabs All, Audits, Actions with counts; filter Approver: me, none, any; columns per the recording, "Waiting" as time since the level started, overdue when past the level's due time) opens the approval: the audit or action it is about, its chain, its history with signatures, and the decision (plan A21).
- **FR-009-06** Approve or Reject needs a comment for a rejection; a signature (drawn on screen, saved as an image) when the level requires it. Approving completes the level; the next level starts or, after the last, the approval is approved. Rejecting ends it: the audit is reopened with the comment as the reason (005 reopen), the action is rejected with the comment (006).
- **FR-009-07** Each step writes the activity log of the audit or action and notifies (006 system notifications `approval_waiting`, `approval_decided`); an overdue level notifies its approvers once.
- **FR-009-08** Analytics settings (007) offer Approved and Rejected once this group ships.

### Group 2: media gallery

- **FR-009-09** The gallery lists every photo, video and document attached to audit answers (005) and action evidence (006) in scope: card view with small, medium or large thumbnails, or list view; tabs All, Photos, Videos, Documents; newest first or oldest first; paging on the server.
- **FR-009-10** Search by file name, question text or question tag; filters per the recording (source audit or action, date, report number, company, location, checklist, department, question, question tag, captured or uploaded by, failed questions only, has comments, action status, stage), plus answer pattern, score range and auditor from the admin recording.
- **FR-009-11** Opening an item shows it large with its audit or action, question, answer, comment, who captured it and when (in the location's time zone), and a link to the record. Download uses a 5 minute link.
- **FR-009-12** Media reports: select up to 200 items and make a PDF (cover with filters used, then each item with its question, answer, audit, location, date and comment); the report is listed under Media reports with its status and a download link for 30 days.
- **FR-009-13** Removing evidence in audits or actions removes it from the gallery; archived audits and actions leave the gallery while archived.

### Group 3: management view and configuration health

- **FR-009-14** Management view, tab Management: one row per manager (users with direct reports in the 002 people hierarchy, scope applied): region (the location hierarchy level chosen in settings), audits completed by their team, average score, overdue actions, repeat failures (006 repeat actions), with the 007 filters and drill down to their locations.
- **FR-009-15** Tab Contracts: one row per third party assignee organisation (email domain of 006 third party assignees): actions assigned, closed on time, overdue, average days to close.
- **FR-009-16** Tab Benchmarking: each location's average score, failure rate and on time action closure against the tenant average and the region average, with the difference. Wording never claims compliance.
- **FR-009-17** Configuration health lists checks with status and a fix link: locations with no assignee rule (006), checklists with failing choices but no action configuration, published checklists not scheduled anywhere (004), schedules with no assignees, users with no role, webhooks failing for 24 hours. Re-run check runs them now; results show when they last ran.

### Group 4: governance and audit trail

- **FR-009-18** Governance (full configuration access): capture location at start and at completion (Off, Optional, Required), stamp camera photos with date, time and location (on or off), allow photos from the device gallery and keep their original date when present (on or off), minimum location accuracy (Standard: 100 m, Strict: 25 m), date format (four choices), Reset to defaults, Save. Changes write the activity log.
- **FR-009-19** Audits (005) apply governance: when location capture is required, the audit cannot start or submit without a position within the accuracy, and says why; positions are stored with the audit; stamped photos carry the stamp drawn in the image and the original kept for the record.
- **FR-009-20** The date format applies to every date shown in the product for that tenant; stored dates stay ISO and UTC.
- **FR-009-21** Audit trail (full configuration access): every create, update, submit, reopen, archive, restore, approval, export and settings change across modules, searchable by user, module, record type, record reference, action and date range, newest first, paged, with export to CSV (up to 50,000 rows).

### Group 5: billing and licences

- **FR-009-22** Billing page (owner only): current plan name, billing cycle (monthly or yearly), licences by tier (used and limit from 002 seat limits), next renewal date and amount in Indian rupees, payment status, and the plan's features from the catalogue.
- **FR-009-23** Change plan and Add more licences open the payment provider's hosted checkout (Razorpay, Decision Q5) for a subscription or a change to it; GetAudits never sees card, UPI or bank details. When the provider confirms payment by a signed webhook, the plan, cycle, expiry and seat limits update and the activity log records it. A failed or cancelled payment changes nothing and says so.
- **FR-009-24** Invoices: the list (invoice, date, description, amount, status) comes from the provider; Download opens the provider's invoice; Export all downloads the list as CSV. Billing address and GSTIN (optional) are kept with the tenant and sent to the provider for invoices.
- **FR-009-33** Renewals are charged by the provider's recurring mandate; a failed renewal shows a banner to the owner, retries per the provider, and after 7 days past expiry the tenant becomes read only (sign in and read, no new audits) until paid. Support can still set plan, expiry and seat limits with the platform support command (for invoiced customers and corrections).
- **FR-009-34** Contact support sends a message to the GetAudits support address with the tenant and plan attached.

### Group 4 (continued): sign-in methods per tenant

- **FR-009-35** Governance offers sign-in methods per tenant: email and password (default), and mobile number with a one-time code. An owner turns each on or off; at least one stays on. Users sign in at a tenant specific address (the tenant code), so the right methods show.
- **FR-009-36** Mobile and one-time code: a 6 digit code sent by SMS, valid 5 minutes, at most 5 attempts per code and 5 codes per hour per number; users need a verified mobile number on their profile (002 users gain mobile and its verification).
- **FR-009-37** Governance sets password expiry for its email and password users (off, 90 or 180 days) with a forced change at the next sign in. Minimum password length follows the sign-in service's rule for every tenant (plan A17) and is shown read only. The sign-in service has no lockout setting (research R14), so governance shows none; one-time codes have their own limits (FR-009-36). The page never offers a setting that does nothing.

### Group 6: people seen and group audits

- **FR-009-25** People seen (configuration): name, optional reference and role text, locations (empty means all), active or archived; list with search, Add, Edit, Archive, Restore.
- **FR-009-26** A checklist can ask for the person seen (003 checklist setting: off, optional, required). The audit start (005) then offers people seen at that location; the choice shows on the audit, the report (006) and as a 007 analytics filter.
- **FR-009-27** Group audits (configuration): a named, ordered set of 2 to 10 published checklists with optional locations; list with Add, Edit, Archive, Restore.
- **FR-009-28** Starting a group audit at a location starts one audit per checklist, all linked by a group reference and shown together; each is answered and submitted on its own; the group shows done when all are submitted.

### Group 7: action schedules and webhooks

- **FR-009-29** Action schedules (actions module): title, action configuration (006), location, assignees, priority, frequency (daily, weekly on days, monthly on a day), time zone of the location, start and optional end date, and how many days before due the action is created. List, calendar and summary views with the recorded filters and columns; Archived schedules; Add task schedule.
- **FR-009-30** A sweeper creates task actions from schedules (source `schedule`, type task) with the due date from the pattern, once per due date, and routes them like any action.
- **FR-009-31** Webhooks (notifications settings, full access): URL (https only), events chosen from the event list, active or paused; each delivery is a POST of the event as JSON signed with an HMAC SHA-256 header using the webhook's secret (shown once, can be rotated); retries with backoff for 24 hours; 20 consecutive failures pause the webhook and notify its owner; Send test; a delivery log per webhook (time, event, status code, duration, attempt).
- **FR-009-32** Private and local network addresses are refused as webhook URLs, at save and at delivery.

## Business rules

- **BR-009-01** An approver cannot approve their own submission; such a level skips to other approvers, or to the next level if none remain, and says so in the log.
- **BR-009-02** A workflow change applies to approvals started after it; running approvals keep their chain.
- **BR-009-03** Media and audit trail results always follow the user's scope.
- **BR-009-04** No GetAudits page or email takes or stores card details (spec Q5).
- **BR-009-05** Management and benchmarking texts never claim compliance or certification.
- **BR-009-06** Webhook payloads hold the event's data only, never tokens, codes or passwords.

## Data

| Service | New tables (forced row-level security) |
|---|---|
| workflows (new) | `workflows` (levels as a JSON array, 009 T2), `approvals`, `approval_steps` (decisions, comments, signature keys), `processed_events`, outbox |
| media (new) | `media_items` (source, record, question, kind, key, size, captured by and at, facets for filters), `media_reports`, `processed_events` |
| platform | `governance_settings` (with sign-in methods and password rules), `audit_trail`, `subscriptions`, `payment_events` (provider webhooks applied once), `billing_profiles`, `sign_in_codes` (hashed); users gain `mobile` and `mobile_verified_at` |
| audits | `people_seen`, `group_audits`, `group_audit_checklists`; audits gain `person_seen_id`, `group_ref`, `approval_status`, start and submit positions |
| actions | `action_schedules`, `schedule_runs`; actions gain `approval_status` |
| notifications | `webhooks`, `webhook_deliveries` |

## Outputs

- Remotes: workflows (Workflows, Pending approvals, approval page, linked from the audits and actions remotes, which show the approval state; plan A21), media (Gallery, Media reports), analytics (Management view, Configuration health), configuration (Governance, Audit trail, Billing, People seen, Group audits), audits (person seen and group audit start), actions (Action schedules), notifications (Webhooks).
- PDFs: media reports.

## Acceptance criteria

- **AC-009-01** Given an audit workflow for a checklist with condition "score below 80" and two levels, when an audit of it scores 70, then it is Pending approval, level 1 approvers see it in Pending approvals, and after both levels approve it is Approved; an audit scoring 90 is not held.
- **AC-009-02** Given a level that requires a signature, when an approver approves without signing, then it is refused; with a signature it is stored and shown in the approval history.
- **AC-009-03** Given a rejection with a comment, when it is saved, then the audit is reopened with that reason and the auditor is notified.
- **AC-009-04** Given photos on audit answers and evidence on an action, when the gallery is filtered to failed questions only at one location, then only matching items show; a removed photo is gone.
- **AC-009-05** Given 3 selected items, when a media report is made, then a PDF with a cover and 3 item pages is listed and downloads.
- **AC-009-06** Given governance requires location at start, when an auditor starts without a position, then the start is refused with the reason; with a position within accuracy it starts and the position is stored.
- **AC-009-07** Given changes in forms, schedules and actions, when the audit trail is filtered by user, then each change appears once with module, record and time.
- **AC-009-08** Given an action schedule weekly on Monday, when the sweeper runs on two Mondays, then exactly two task actions exist with the right due dates, even if the sweeper runs twice.
- **AC-009-09** Given a webhook on `audit.submitted`, when an audit is submitted, then one signed POST is delivered and logged; a receiver returning 500 is retried; a private address is refused at save.
- **AC-009-10** Given tenant B ids, when any new endpoint is called by a tenant A user, then nothing from tenant B is returned (cross-tenant test for every new table).
- **AC-009-11** Every new page passes an automated accessibility check with no serious or critical issues.
- **AC-009-12** Given the owner adds 5 Full licences through checkout, when the provider's signed payment webhook arrives, then the seat limit rises by 5 once (a repeated webhook changes nothing), and a webhook with a bad signature is refused.
- **AC-009-13** Given a tenant with mobile sign-in on, when a user with a verified mobile asks for a code, then a code is sent and signs them in once; a wrong code 5 times blocks that code; a tenant with mobile sign-in off does not offer it.

## Out of scope

- Automations: the recording is a concept page ("collected ideas, nothing here is built yet") with no rules defined (Decision Q6).
- AI insights tab and Satisfaction column (Decision Q7).
- Single sign-on and PIN sign-in (Decision Q4: single sign-on comes later).
- Taking or storing card, UPI or bank details in GetAudits (Decision Q5: the provider's hosted checkout does this).
- Public API keys (Decision Q8); webhooks are built.
- The demo portal's internal accounts page (an internal test page, out of scope per screen coverage).

## Decisions (recommended options, approved by merge)

| # | Question | Decision |
|---|---|---|
| Q1 | One feature or several? | One folder, seven groups that ship on their own, each ending with its own end to end test. |
| Q2 | Where do approvals live? | A new workflows service and remote: they own workflow definitions and approval state, consume `audit.submitted` and `action.changed`, and send `approval.started` and `approval.decided`, which audits and actions apply to their own `approval_status`. |
| Q3 | Where does the gallery index live? | A new media service: audits and actions send `media.added` and `media.removed` events; the gallery never reads their schemas. |
| Q4 | Sign-in policies in governance? | Product owner, 20-12-2026: both email and password and mobile with a one-time code, chosen per tenant; single sign-on later. Built in group 4 (FR-009-35 to 37). Sending SMS to Indian numbers needs DLT registration of the sender and message template with an Indian telecom operator (a product owner step before going live; listed in the runbook). |
| Q5 | Payments? | Product owner, 20-12-2026: an Indian provider. Recommended and used: Razorpay (subscriptions, hosted checkout, UPI and cards, recurring mandates, signed webhooks). GetAudits never takes or stores card, UPI or bank details. Prices, tax and the merchant account are the product owner's to set up; fees and terms must be checked with the provider. |
| Q6 | Automations? | Not built: the recording defines nothing to build, and a placeholder page is not allowed. |
| Q7 | AI insights and Satisfaction? | Not in 009. AI uses Amazon Bedrock (product owner, 20-12-2026) and belongs to feature 010 with Copilot; satisfaction has no data source in GetAudits. |
| Q8 | API and webhooks? | Webhooks are built (FR-009-31). Public API keys wait for a decision on a public, versioned API. `[NEEDS CLARIFICATION: public API scope]`. |
| Q9 | What do the governance levels (75, 85, 95 percent; Optional and Required; Standard and Strict) mean? | Off, Optional and Required set location capture; Standard and Strict set location accuracy; the percentage levels are read as a pass mark for ratings, which 005 already has per checklist, so they are not repeated here. |
| Q10 | Group audit meaning (older admin recording only)? | A named set of checklists started together at one location, each kept as its own audit linked by a group reference. |
| Q11 | Person seen meaning? | A tenant list of people (not users) an audit can record as observed, used as a filter. |
| Q12 | Contracts tab? | Third party assignee organisations from 006, by email domain. |
| Q13 | How are licences priced and changed (009 T18)? | Recommended and built, for the product owner's review: one Razorpay subscription per tenant whose quantity is the Full licences, priced per Full licence for the plan and cycle; each plan includes a number of Lite and Guest seats (or no limit). Prices live in Razorpay and in each environment's plan catalogue. A change to a live subscription is made in place where Razorpay allows (it prorates); where it cannot (UPI, eMandate) a new checkout replaces it and the old subscription is cancelled once the new one is active, with no automatic credit for unused days (refund by hand in Razorpay if wanted). Billing name, address and GSTIN go with the subscription as notes, as Razorpay's subscription API takes no address (R13). |
