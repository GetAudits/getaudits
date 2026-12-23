# 020. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #599, story #600 (US-020-01), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Sign-in frame: brand panel, form card, every sign-in page, tests (#601) | FR-020-01 to 06; AC-020-01, 03, 04 | `web/host/src/shell/SignInFrame.tsx`, `signIn.tsx`, `host.css`, tests | The three pages use the frame; frame tests and the existing sign-in tests pass; axe clean | to do |
| T2 | Visual shots, e2e check and docs (#602) | AC-020-01, 02 | `web/e2e/tests/visual.spec.ts`, README, handbook | Sign-in shot at four widths in both themes with nothing sticking out | to do |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
