# 032. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | Both tables have forced row-level security and a cross-tenant test |
| 3 Server-side access | Yes | Each record is checked on the server at check, Apply and Undo |
| 5 Activity log | Yes | FR-032-09 |

## Data (platform schema)

- `bulk_changes`: `id`, `tenant_id`, `kind` (`location`, `user`), `change` (jsonb, what was asked), `created_by`, `created_at`, `applied_at`, `undone_at`, `undone_by`, `counts` (jsonb).
- `bulk_change_items`: `tenant_id`, `change_id`, `entity_id`, `before` and `after` (jsonb, only the fields that change), `state` (`ready`, `same`, `refused`, `changed`, `skipped`, `undone`), `reason`.
- Rows are never deleted. A check that is not applied within an hour can no longer be applied.

## How it works

| Part | Where | What |
|---|---|---|
| Rules | platform `bulk.py` | The rules of a single edit, moved out of the two routes into functions both use, so they cannot drift apart. References (tags, node, role, locations) are read once for the whole change |
| API | platform `routes/bulk.py` | `POST /bulk/{kind}/check` with ids or the list's filters; `POST /bulk/{id}/apply`; `POST /bulk/{id}/undo`; `GET /bulk`; `GET /bulk/{id}` in pages |
| Apply | same | Locks the change row, so a second call finds it applied (AC-032-08). Locks the records in id order, so two changes cannot block each other for ever |
| Changed since | same | Compares the fields being changed with the `before` kept at the check |
| Undo | same | The same path with `after` and `before` swapped |
| Screens | `configuration` | Tick boxes in the shared table, a bar with the count and Change, the form, the check and Past changes |
| Table | `ui-kit` `DataTable` | Optional selection: labelled boxes, a page box, and cards that can be ticked on a phone |

## Order of release

Database and service first, then the screens. Nothing existing changes until someone uses it.

## Assumptions

| Assumption | Status |
|---|---|
| 500 records fit the time limit | Pending: measured in T1 (AC-032-09) |
| 24 hours to undo | Decided, open for review |
| Schedules follow as a later part | Decided, open for review |
