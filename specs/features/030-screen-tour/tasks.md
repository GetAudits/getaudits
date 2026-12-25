# 030. Tasks

Board: epic #496, feature #709, story #710 (US-030-01), task below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | The tour on every screen (#711) | FR-030-01 to 09; AC-030-01 to 04 | `web/host/src/tour`, account menu | The first visit starts the tour, Skip and Close end it for good, and it can be asked for again | done |

## Implementation log

- 25-12-2026: spec, research, plan and tasks written with the work, after the product owner's request of the same day (constitution amendment 1).
- Tours do not start by themselves in a browser driven by a test tool, so they do not cover the screens other tests check. The tour's own browser test switches that off.
