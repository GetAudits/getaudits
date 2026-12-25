# 030. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 3 Server-side access | Yes | The tour points only at what the screen already shows |
| 6 Accessibility | Yes | A labelled dialog, focus kept inside and returned, Escape, no motion when the device asks for less |

## Parts

| Part | Where | What |
|---|---|---|
| Gate | `web/host/src/tour/TourGate.tsx` | Decides whether the open screen's tour is due, and listens for the account menu's request |
| Tour | `web/host/src/tour/Tour.tsx`, `tour.css` | Waits for the screen, then the light and the card. Its own chunk |
| Stops | `web/host/src/tour/steps.ts` | The frame, the parts every screen shares, and the screens with words of their own |

No packages, no service change.

## Assumptions

| Assumption | Status |
|---|---|
| Seen tours are kept on the device | Decided, open for review |
