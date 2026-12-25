# 020. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

A host component, `SignInFrame`, replaces `Centered` on the three sign-in pages (R1). It is a two-column grid at 960 pixels and wider: a navy brand panel and the form on a raised card. Below 960 pixels the panel is a band above the card. Built from kit parts and existing tokens (R2); no service, API or package change.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 to 5, 7 | Not touched | No data, access or logging change |
| 6 Field first | Yes | Phones get the compact band; the form comes first in reading order after the band |
| 8 Report, never certify | Yes | The panel's words describe features, with no compliance or customer claims (FR-020-02) |

## Parts

| Part | Where | What |
|---|---|---|
| `SignInFrame` | `web/host/src/shell/SignInFrame.tsx` | `main` with the brand panel (`aside`: headline, sentence, the example audit card hidden from screen readers, six points as a list, three steps as an ordered list) and the card (`section` with the heading, an optional lead line and the page's content), copyright under the card |
| Moving picture | `web/host/src/shell/MovingPicture.tsx` (the people and the player, shared with sign-up), `SignInScene.tsx`, `sceneMotion.ts` | An inline drawing of two people whose parts move with the browser's own animation calls, on one 17 second loop; a button pauses it, and under reduced motion it never starts. No new package and no image files |
| Styles | `web/host/src/shell/signIn.css`, imported by the frame so it loads with the sign-in chunk | `.ga-signin` grid, panel, points, steps, example card, card; one breakpoint at 60rem; tokens only; keyframes timed from the motion tokens and switched off under reduced motion |
| Pages | `web/host/src/shell/signIn.tsx` | The three pages use the frame; their forms are unchanged |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | The headline and points are fixed English text in the host, like the rest of the sign-in page. | Decided |
| A2 | The panel is decorative apart from its words: no images, so nothing to load or describe. | Decided |
| A3 | The brand panel keeps the navy menu colours in both themes, so light and dark look alike on the left. | Decided |

## Tests

Host unit tests for the frame: panel words, heading, lead line, one level 1 heading, axe clean. Existing sign-in tests unchanged. Visual suite: the sign-in page at 390, 820, 1280 and 1920 pixels in light and dark, with the "nothing sticks out" check.
