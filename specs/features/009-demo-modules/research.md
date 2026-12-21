# 009. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 009 Demo-only modules |

## Inputs read

- Demo portal mapping `screens/output-demo/mapping/` (read through a digest of interface text and shapes only): `workflow-workflow-and-approvals-workflows`, `workflow-workflow-and-approvals-pending-approvals`, `operations-media-gallery`, `configuration-billing-and-subscriptions`, `configuration-governance`, `dashboards-and-insights-management-view-concept`, `workflow-automations-coming-soon`, `operations-tasks-and-actions-schedules-coming-soon`, `operations-tasks-and-actions-api-and-webhooks-coming-soon`, `operations-tasks-and-actions-configuration-health-coming-soon`.
- The admin recording: audit workflow and action plan workflow lists (filters Company, Checklist, Location, Name; Create; Audit Export, Action Plan Export), approver and follow up approver pages (shell only), gallery (filters Reference Number, Checklist, Location, Location Tags, Status, Question, Answer Pattern, Score Range, Auditor, dates), payments and plans (Manage, Add More Licences, View Invoice, Contact Support, Monthly and Yearly, plan comparison), Group Audit (list, Add Group Audit, Save, archived), Person Seen (list, Add, Active, Save), tenant audit trail.
- 006 spec Decisions Q8 and Q9 (coming soon pages, group audit and person seen moved to 009); screen coverage rows for 009 and the unassigned list (configuration health, API and webhooks, audit trail).
- This repository: 005 audits (submit, reopen, attachments), 006 actions (review, reject, third party assignees, repeat detection, evidence, sweeper), 006 notifications (system notifications, delivery log, consumer), 002 platform (seat limits, people hierarchy, support command), 007 analytics (filters, scope, internal reads).

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | What does a workflow hold? | Name, company, locations, checklists, submitted by, approver chain, pending count; conditions and signature appear as filters; separate audit and action workflows. | demo Workflows; admin audit workflow | High |
| R2 | What does pending approvals show? | Type, reference, company, location, submitted by, workflow, current level, waiting on, waiting time; tabs by type; approver filter with me and none; due status. | demo Pending approvals | High |
| R3 | What does the gallery filter by? | 14 filters in the demo (source, date, reference, company, location, checklist, department, question, question tag, captured by, failed only, has comments, action status, stage) plus answer pattern, score range and auditor in the admin recording; views card and list with thumbnail sizes; Media and Media reports. | demo Media gallery; admin gallery | High |
| R4 | What does billing show? | Invoices (invoice, date, description, amount, status), change plan, add licences, payment method, billing address, export, download; admin adds monthly and yearly and a plan comparison. | demo Billing; admin payments and plans | High |
| R5 | What does governance hold? | Sign-in methods (email and password, mobile and one-time code needing SMS or WhatsApp, mobile and PIN), password expiry, failed attempts, lock time, single sign-on, location capture at start and completion, photo stamping, gallery photo details, date format, and level choices (75, 85, 95 percent, Off, Optional, Required, Standard, Strict). | demo Governance | High (meaning of levels: Medium) |
| R6 | What is the management view? | A concept: "What GetAudits analytics could give managers and directors", columns Manager, Region, Audits, Avg score, Overdue, Repeat failures, Satisfaction; tabs Management, Contracts, Benchmarking and compliance, AI insights. | demo Management view | High |
| R7 | Are automations defined? | No: "Concept page: collected ideas, nothing here is built yet." | demo Automations | High |
| R8 | What are task schedules? | Recurring task rounds: date, timeframe, title, company, location, frequency, task configuration, assignees, status; list, calendar and summary views; archived; add task schedule. | demo Tasks and actions Schedules | High |
| R9 | What are API and webhooks? | Keys (name, created, last used, status) and webhooks (URL, events, status, last delivery), copy and send test. | demo API and webhooks | High |
| R10 | What is configuration health? | Re-run check and fix links to add an assignee rule, a checklist rule, or open API and webhooks. | demo Configuration health | High |
| R11 | What are group audit and person seen? | Admin pages with a list, add and archive; person seen has a name and active flag; their detailed fields are not recorded. | admin recording | Medium |
| R12 | Does any existing service own approval state or a media index? | No. Audits own attachments, actions own evidence; neither has approval state. | 005, 006 code | High |
| R13 | What does Razorpay offer for subscriptions, invoices and webhooks (009 T18, read 21-12-2026)? | REST at `https://api.razorpay.com/v1`, HTTP basic auth with key id and secret; test and live keys are separate. `POST /subscriptions` (plan_id and total_count required; quantity, customer_notify, notes up to 15) returns `short_url`, the hosted checkout, and status `created`; statuses created, authenticated, active, pending, halted, cancelled, completed, expired (paused appears in webhooks). `PATCH /subscriptions/{id}` changes plan_id or quantity of an authenticated or active subscription, `schedule_change_at` now or cycle_end; now charges or refunds the prorated difference and sends `subscription.updated`; UPI and eMandate subscriptions cannot be updated. `POST /subscriptions/{id}/cancel` with `cancel_at_cycle_end`. `GET /invoices/?subscription_id=` lists invoices (id, date, amount, currency, status draft, issued, partially paid, paid, expired, cancelled, short_url, line_items). Webhooks: header `X-Razorpay-Signature`, HMAC SHA-256 of the raw body with the webhook secret, hex; `x-razorpay-event-id` is unique per event; order is not guaranteed. Events include subscription.authenticated, activated, charged, updated, pending, halted, cancelled, completed and payment.failed; the subscription is at `payload.subscription.entity`. Amounts in paise, times in Unix seconds. Not confirmed: whether `subscription.charged` also fires for the first payment, and how to set a billing address on invoices (the customer API has GSTIN but no address field). | razorpay.com/docs: api/payments/subscriptions/create-subscription, update-subscription, fetch-subscription-id, cancel-subscription; payments/subscriptions/update, states; webhooks/validate-test, webhooks/subscriptions, webhooks/payments; api/payments/invoices/fetch-all; payments/invoices/states; api/customers/create | High (Medium for the two unconfirmed points) |

## Not found in the recordings

- Approval rules beyond the filter names (conditions, levels, due times): designed in the spec.
- Invoice data source and payment provider: none recorded; Razorpay chosen by the product owner (spec Q5), its API in R13.
- Fields of group audit and person seen: designed in the spec.
- Automation rules: none defined.
