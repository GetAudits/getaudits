# 024. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## R1. Opening another module's dialog

Remotes never import each other. The host gives `loadModule(remote, exposed)` (`web/packages/host-contract/src/types.ts`), used by audits for `actions/RaiseAction` and by copilot for `forms/UseAiDraft`. The exposed component builds its own API client from the host.

## R2. The create forms

`LocationFormDialog`, `PersonSeenFormDialog`, `GroupAuditFormDialog`, `DepartmentFormDialog` and `CustomFieldFormDialog` in the configuration remote each take `onClose` and a save function, so a small wrapper can expose them.

## R3. Checklists

`POST /library/templates/{id}/use` makes a draft from a template and `POST /checklists/{id}/publish` publishes it (`services/forms`). The schedule wizard reads published checklists from forms, so it sees a new one at once. Audits reads its own copy (`audits.checklists`), filled from events; the relay runs every minute (`deploy/terraform/modules/service/main.tf`).

## R4. Dialogs inside forms

The kit `Dialog` is a portal. React still bubbles its submit event to a form around it, so the add dialog must stop that event.
