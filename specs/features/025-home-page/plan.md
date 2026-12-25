# 025. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenant isolation | Yes | One existing route, which filters by scope |
| Entitlement on the server | Yes | The page only hides; each screen still checks |

## Parts

| Part | Where | What |
|---|---|---|
| Logo link | `web/packages/ui-kit/src/layout/AreaMenu.tsx`, `menu.css` | A `homeHref` that makes the mark a link |
| Phone link | `web/host/src/shell/HostShell.tsx`, `host.css` | The shield in the header at 48rem and below |
| Page | `web/host/src/shell/AreasPage.tsx`, `areasPage.css` | Its own chunk: strip, key, areas, descriptions |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | A test fails when a screen in the menu has no description | Decided |
| A2 | No new package | Decided |
