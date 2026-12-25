# 024. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

The configuration and forms remotes expose their create forms. A small hook in `ui-parts` loads one through the host when its button is pressed and passes back the new item. Pages read their list again and choose it.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | Existing routes only |
| 5 Activity log | Yes | The existing create routes log |
| Entitlement on the server | Yes | The button follows the person's rights; the service checks them again |

## Parts

| Part | Where | What |
|---|---|---|
| Add button | `web/packages/ui-parts/src/useAddInPlace.tsx` | Hook giving `button`, `dialog` and the failure message; no kit code, the host is passed in |
| Exposed dialogs | `web/remotes/configuration/src/add/` | `AddLocation`, `AddPersonSeen`, `AddGroupAudit`, `AddDepartment` |
| Add checklist | `web/remotes/forms/src/library/AddChecklist.tsx` | Template search, name, create and publish |
| Uses | audits, schedules, actions, forms and configuration remotes | As the spec's table |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | Every exposed dialog takes `onClose` and `onAdded({ id, name })`, plus the company or location to start from | Decided |
| A2 | Start pages look for the new checklist every 3 seconds for up to 2 minutes, then say to try again shortly | Decided |
| A3 | No new package | Decided |
| A4 | Each kind that can be added is one row in `ADDABLE` (`ui-parts/add-here`): its module, dialog, name and permissions. A form offers it with one `AddHere`; `useMore` keeps new items beside the loaded list, so the form is never reloaded | Decided |
| A5 | The three copies of the pick list are one part in `ui-parts` | Decided |
