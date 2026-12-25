# 020. Tasks

RPI phase 2 output. Follow in order; every task test first. Each module a task touches raises its patch version (012).

Board: epic #496, feature #599, story #600 (US-020-01), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Sign-in frame: brand panel, form card, every sign-in page, tests (#601) | FR-020-01 to 06; AC-020-01, 03, 04 | `web/host/src/shell/SignInFrame.tsx`, `signIn.tsx`, `signIn.css`, tests | The three pages use the frame; frame tests and the existing sign-in tests pass; axe clean | done |
| T2 | Visual shots, e2e check and docs (#602) | AC-020-01, 02 | `web/e2e/tests/visual.spec.ts`, README, handbook | Sign-in shot at four widths in both themes with nothing sticking out | done |

## Implementation log

- 23-12-2026: spec, research, plan and tasks written together (constitution amendment 1).
- 23-12-2026, T1 (#601): `SignInFrame` frames `/login`, `/login/<company code>` and the callback. Product owner, while it was being built: "left side add more informative" and "add something animation, more enriched animation". So the panel carries six points instead of three (audits on any device, act on what fails, every site at a glance, schedules, reports, the builder), a "How it works" strip of three steps and an example audit card (decorative, hidden from screen readers, labelled "Example audit"). Motion: the panel and card rise in, two glows drift, the example's rows tick in one by one, the last fails and shows "Action raised" while its score ring fills, and the steps light in turn. Every duration comes from the motion tokens, nothing bounces, and under reduced motion nothing moves and each part shows its finished state. The points, steps and example show from 60rem; narrower screens get the band with the mark, headline and sentence. Spec FR-020-02 and plan Parts updated. Tests: `web/host/tests/signInFrame020.test.tsx`; `app.test.tsx` now finds the brand mark in the panel.
- 23-12-2026, T2 (#602): the visual suite opens the sign-in frame at 390, 820, 1280 and 1920 pixels in light and dark, checks axe, reduced motion and that nothing sticks out, and expects the points only from 960 pixels. Checked by hand at 390 and 1440 pixels in both themes and with motion on.
- 23-12-2026, T1: the frame's styles first went in `host.css`, which put the host's first load 1.2 KB over its 184 KB budget; they moved to `web/host/src/shell/signIn.css`, imported by the frame, so they load with the sign-in chunk (183.8 KB). Plan and research updated.
- 23-12-2026, CodeAnt on #604: the reduced-motion rule also stopped the Sign in button's busy spinner, which the kit keeps turning slowly so a person still sees that sign-in is working. The rule now leaves `.ga-button__spinner` out; a test in `signInFrame020.test.tsx` pins it.
- 25-12-2026 (#668): product owner: the audit strip and "One audit, 44 questions" do not feel right, use people and animation. The panel now shows two people at work (FR-020-07): one checks a site and marks a blocked fire exit, the other carries the box away. Looked at at eleven moments of the loop, on a laptop and a phone, and with reduced motion.
