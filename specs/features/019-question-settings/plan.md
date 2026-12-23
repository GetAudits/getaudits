# 019. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

- **Shared model:** five optional fields on questions (R3).
- **Forms service:** publish drops disabled questions and refuses conditions on them; picture upload and read links; an internal operation for the run's picture link.
- **Audits service:** the submitted event's failed questions carry the new keys; the run asks forms for a picture link.
- **Actions and notifications:** act on `actionRequired` and `notifyOnFail` from the event.
- **Forms remote:** the settings panel groups, row marks, Tag filter and "Show disabled questions".
- **Audits remote:** the picture in the run.
- **Terraform:** audits gets the forms function and an invoke grant (additions only).

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Yes | Picture keys under the tenant prefix; the internal link checks the caller's tenant; cross-tenant test |
| 3 Entitlement on the server | Yes | Upload needs checklist edit access; the run link needs access to the audit |
| 4 A submitted audit is evidence | Yes | Published versions are frozen; the event carries what was true at submit |
| 5 Every change is logged | Yes | Settings save through the draft save, which logs; actions and emails log as today |
| 6 Field first | Yes | The picture loads small first and opens full size on request |
| 7 Times exact and local | Not touched | |
| 8 Report, never certify | Yes | Email wording states facts only |
| 9 AI drafts, people decide | Not touched | |
| 10 Personal data minimised | Yes | Notify stores ids, not addresses |
| 11 Boundaries of the build | Yes | No service reads another's schema or bucket; remotes call only their own service |
| 12 Accessible basics | Yes | Picture alt text, switches with names, panel groups as today |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Fields are added with defaults to `_Question` (enabled, picture, tagIds) and `_ChoiceQuestion` (notifyOnFail, actionRequired); camelCase on the wire as the rest of the model. | Decided |
| A2 | Publish copies the draft minus disabled questions (and empty containers are kept); the publish check runs on the draft first and refuses a condition on a disabled question. | Decided |
| A3 | Pictures: `POST /checklists/{id}/pictures` returns a presigned upload for `<tenant>/question-pictures/<checklist>/<new id>` (tenant first, as template request files; changed in T3); `GET /checklists/{id}/pictures/{key}` returns a read link for the builder. Same bucket as template requests (forms already has write access). | Decided |
| A4 | Forms internal operation `picture_link` `{checklistId, key}` returns a read link valid 10 minutes, only for a key under the caller tenant's prefix. Audits exposes `GET /audits/{id}/questions/{questionId}/picture` that checks access and returns that link. | Decided |
| A5 | Actions: raise for a failed question when `apply_mode == on_failure` or the question's `actionRequired`; with no applying configuration, the default configuration (A6 of 006) applies. | Decided |
| A6 | Notifications: on `audit.submitted`, for each failed question with notify set, one email per person (users plus members of roles), through `send` with the person's channel settings; system notification `question_failed`, which administrators can turn off or limit like the others (changed in T2 from a template). | Decided |
| A7 | Tags are the organisation's tags (platform), as checklists use; the builder reads them through the forms lookups it already loads. | Decided |

## API

| Service | Change |
|---|---|
| forms | Content fields (A1); `POST /api/forms/checklists/{id}/pictures`, `GET /api/forms/checklists/{id}/pictures/{key}`; internal `picture_link` |
| audits | `GET /api/audits/audits/{id}/questions/{questionId}/picture`; event `failed_questions[]` gains `actionRequired`, `notifyUserIds`, `notifyRoleIds`, `tagIds` |

All additive; no version change of either API.

## Screens and parts

- Builder settings panel: Enabled switch beside Mandatory; Picture block under Help (upload, preview, replace, remove); "When it fails" group (people and roles pickers, Action required switch, the hint when no answer is failed); Tags picker under Details.
- Builder rows: "Off" mark and dimmed when disabled; tag chips; View menu "Show disabled questions"; toolbar Tag filter.
- Audit run: picture under the question text, button "View full size" opening a dialog.

## Outputs

The "question-failed" email (A6).

## Packages

None new.

## Risks

- A long list of notify recipients in one tenant could send many emails at once; capped at 10 users and 5 roles per question.
- The picture link needs the Terraform grant before the run can show pictures on AWS; the run shows "Picture not available" when the link fails, never an error page.
