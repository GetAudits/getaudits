# 019. Question settings: enabled, picture, notify on failure, action required, tags

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 003 (checklist content, builder), 005 (audit run, submit event), 006 (actions on failure, notifications), 018 (question settings in the properties panel) |
| Business spec | Product owner, 23-12-2026: two screenshots of a recorded builder's question settings panel ("refer this", "one more reference") and "refer the form builder recording more". The panel shows, per question: Mandatory, Enabled, Responses (default comments, default value, score), Help, Add or edit picture, Email notification, Action plan, Tags and Hyperlinks (0 of 5). This answers 018 open question 5. |
| Rules used | [Screen standards](../../screen-standards.md) 5 (builders) |
| Remote / service | `services/shared` (checklist content), `services/forms` (publish, picture upload, internal picture link), `services/audits` (run, submit event), `services/actions` (raise on a required question), `services/notifications` (notify on a failed question), `web/remotes/forms` (settings panel, rows, View menu), `web/remotes/audits` (picture in the run) |

## Why

Our question settings (003, moved into the properties panel by 018) already cover mandatory, answers with colour, score and failed, help, default comments and up to five links. The recorded builder also lets an author, on the question itself: switch a question off without deleting it, show the auditor a reference picture, have someone emailed when it fails, require an action plan when it fails, and tag it. Today the last two need a separate actions configuration or custom notification set up elsewhere, so authors cannot see from the question what will happen when it fails.

## Users and goals

| Persona | Goal |
|---|---|
| Checklist author | Sets, on the question, what happens when it fails and what the auditor sees, without leaving the builder |
| Auditor | Sees a reference picture of what good looks like while answering |
| Manager | Is told when a question they care about fails, and knows an action will follow |

## User stories

- **US-019-01** As a checklist author, I want to switch a question off without losing it, so that I can bring it back later.
- **US-019-02** As a checklist author, I want to add a reference picture to a question, so that auditors know what to look for.
- **US-019-03** As a checklist author, I want to choose, on the question, who is emailed and whether an action is required when it fails.
- **US-019-04** As a checklist author, I want to tag questions and find them by tag in the builder.

## Functional requirements

| ID | Requirement |
|---|---|
| FR-019-01 | A question has `enabled` (default true). A disabled question stays in the draft, shows on its row as "Off" and dimmed, and is left out of the published version; the builder's View menu has "Show disabled questions" (on by default). |
| FR-019-02 | Publishing refuses a checklist where an enabled question's condition depends on a disabled question, naming both. |
| FR-019-03 | A question may have one reference picture (JPEG, PNG or WebP, at most 10 MB, the shared upload limits). The author uploads it from the settings panel (the browser sends it straight to private storage with a short-lived link), sees it, replaces it or removes it. |
| FR-019-04 | In the audit run the picture shows under the question text, with the question's text as its alternative text, opened full size on request; the run reads it through a short-lived link the audits service gets from the forms service. |
| FR-019-05 | A choice question has `notifyOnFail`: people (at most 10 users) and roles (at most 5) who are emailed when an audit is submitted with that question failed. The email names the checklist, the location, the question and the answer, and links to the audit. |
| FR-019-06 | A choice question has `actionRequired`. When an audit is submitted with that question failed, an action is raised for it even if the applying actions configuration raises by hand only; the configuration still sets assignees and due dates, and the default configuration applies when none matches. |
| FR-019-07 | A question has `tagIds` (at most 10 tags from the organisation's tags). Tags show as chips on the question row; the builder's toolbar has a Tag filter. |
| FR-019-08 | The settings panel shows these in its folding groups: Enabled with Mandatory at the top; Picture under Help; "When it fails" (notify, action required) under Rules for choice questions; Tags under Details. Changes save as they are made (018 FR-018-17). |
| FR-019-09 | The submitted audit event's failed questions carry `actionRequired`, `notifyUserIds`, `notifyRoleIds` and `tagIds`, added to the existing `id` and `text`, so actions and notifications decide without reading forms. |

## Business rules

- BR-019-01: A disabled question never reaches an audit: it is not in the published version, so scores, reports and analytics are unchanged by its existence.
- BR-019-02: Notify and action required apply to failed answers only; a question with no answer marked failed cannot set them (the panel explains why).
- BR-019-03: A picture is tenant data: stored under the tenant's prefix, read only through short-lived links, never public.
- BR-019-04: Emails follow each person's notification settings (006): a person who turned email off is not emailed.
- BR-019-05: Only the recording's content is a reference; no wording, layout or picture is copied (018 BR-018-01).

## Data

Additions to the shared checklist content (`services/shared`), all optional with defaults, so existing drafts and versions stay valid:

| Field | On | Shape |
|---|---|---|
| `enabled` | every question | boolean, default true |
| `picture` | every question | `{ key, name, contentType }` or null |
| `notifyOnFail` | choice questions | `{ userIds: Id[] (max 10), roleIds: Id[] (max 5) }`, default empty |
| `actionRequired` | choice questions | boolean, default false |
| `tagIds` | every question | Id[] (max 10), default empty |

## Outputs

- The email "A question failed" (FR-019-05), through the notifications service's existing email channel.
- The audit run shows the picture (FR-019-04).

## Acceptance criteria

- AC-019-01: Given a draft with a disabled question, when it is published, then the published version has no such question and an audit started from it does not ask it.
- AC-019-02: Given an enabled question whose condition depends on a disabled one, when the author publishes, then publishing is refused and the problem names both questions.
- AC-019-03: Given a question with a picture, when an auditor opens it in the run, then the picture shows with the question's text as alternative text.
- AC-019-04: Given a question with notify set to a manager and an audit submitted with it failed, then that manager gets one email naming the checklist, location, question and answer.
- AC-019-05: Given a question with action required, the applying configuration set to raise by hand, and an audit submitted with it failed, then one action is raised for that question.
- AC-019-06: Given questions with tags, when the author filters the builder by a tag, then only questions with that tag show.
- AC-019-07: Given a question whose answers include none marked failed, when its settings open, then notify and action required are off and say "Mark an answer as failed to use these."
- AC-019-08: Given a checklist saved before this feature, when it opens, then every question is enabled, with no picture, no notify, no action required and no tags, and it publishes as before.

## Out of scope

- Default value per question beyond today's (text has a default today; others keep theirs).
- Pictures on answers, sections or pages.
- Notifying by email address outside the organisation.
- Analytics by question tag (a later analytics change).

## Open questions

1. A disabled question is removed from the published version rather than published as hidden. Recommended: removed (applied); nothing downstream needs to learn about it.
2. Notify recipients are users and roles of the organisation, not free email addresses. Recommended: users and roles (applied); free addresses bypass people's own notification settings.
3. Action required raises an action even when the configuration raises by hand. Recommended: yes (applied); the configuration still decides assignees and dates.
4. One picture per question. Recommended: one (applied), as in the reference.
5. 018's open question 5 said the builder lacks hyperlinks; it has them (003, up to five). Recommended: no change to links; noted here as a correction.
