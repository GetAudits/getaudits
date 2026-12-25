# 023. Plan

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |
| Research | [research.md](research.md) |

## Summary

Change the shared parts first, so every screen takes the new look at once: tokens, type and kit styles, then the menu, then the strip. After that, each module's screens are brought to their wireframes, one module per pull request. The product works after every step.

## Constitution check

| Article | Complies | Notes |
|---|---|---|
| 1 Spec before code | Yes | This spec, research, plan and tasks |
| 2 Tenants never see each other | Yes | `marks` is read inside the existing tenant-scoped query; its test runs under row-level security |
| 3 Entitlement on the server | Yes | The menu only hides |
| 4 A submitted audit is evidence | Yes | Marks are read, never written |
| 5 Every change is logged | Not touched | |
| 6 Field first | Yes | Phone bar, 44 px targets, bar hidden in a run |
| 7 Times exact and local | Not touched | |
| 8 Report, never certify | Yes | The strip shows answers; no wording claims compliance |
| 9 AI drafts, people decide | Not touched | |
| 10 Personal data minimised | Yes | `marks` holds no question text and no answer text |
| 11 Boundaries of the build | Yes | Area map in the host; no remote imports another |
| 12 Accessible basics | Yes | AC-023-05 and 06 |

## Assumptions

| # | Assumption | Status |
|---|---|---|
| A1 | The host holds the area map in `web/host/src/menu/areas.ts`: areas, headings and page ids (`<remote>/<path>`, the ids 017 uses). The manifest contract does not change | Decided |
| A2 | A page no area names falls back by its module's group: `operate` to Audits, `setup` to Setup, `insights` to Insights, none to Setup | Decided |
| A3 | The pages in R3 are added to `pages` in their `remote.json` with the action their screen checks (R4). My account is a host page, so the area map holds it directly. Guides gets a small index page in forms | Decided |
| A4 | Kit tokens keep their names and take the wireframes' values. New tokens: `--ga-color-mark`, `--ga-color-mark-fail`, `--ga-color-mark-na`, the same three as `--ga-color-sidebar-mark*`, `--ga-font-stretch-display`. `--ga-font-family-display` points at Archivo until nothing uses it | Decided |
| A5 | `marks` is a string with one letter per visible question (`p` passed or answered, `f` failed, `n` not applicable, `o` unanswered) and `.` between sections, for example `pppfp.ppn`. It is built from `walk`, `visible_questions` and `failed_questions`. List requests load each checklist version once. `marks` is null when the version cannot be read | Decided |
| A6 | Kit `AuditStrip` takes `marks` and an optional current question. With the figure (`Score`) it replaces `Instrument` for one audit, and `ScoreBar` does for a score over many; `Instrument` is deleted when its last use goes | Decided |
| A7 | Host size stays within 184 KB: folding, nesting and their saved choice leave as the rail and column come in, and the signed-in frame is its own chunk, fetched while the session loads | Decided |
| A8 | Screenshots of the visual suite change with every group, so each pull request updates only the pages it changed, after a person has looked at them | Decided |
| A9 | A workspace package, `web/packages/ui-parts`, holds the larger parts only some remotes use (charts, stepper, reorder list, column chooser, card). Those remotes bundle it; it holds no kit code, so the kit still comes only from the host | Decided |

## API

| Service | Change |
|---|---|
| audits | `AuditOut` gains optional `marks: string or null`. Additive, so no new version. The public API does not change |
| actions | The source audit's marks come from the audits read the action page already makes; if it makes none, T7 leaves the strip off and records it |

## Screens and parts

- Kit: `tokens.css`, `kit.css`, `AreaRail`, `AreaPages`, `AreaBar`, `AuditStrip`.
- Host: `menu/areas.ts`, `menu.ts`, `HostShell.tsx`, `CommandPalette.tsx`, `fonts.css`, sign-in pages.
- Remotes: screens in their wireframe's order; `remote.json` entries (A3).
- `specs/screen-standards.md`: section 1 (breadcrumb and frame), the display serif and the `Instrument` ring rules are updated in T1 and T3.

## Outputs

Report PDF: strip and type family, in the reports group (T6).

## Packages

Add `@fontsource-variable/archivo` (5.3.x, OFL-1.1). Remove `@fontsource-variable/inter` and `@fontsource-variable/newsreader`.

## Versions

Kit changes raise the host and every remote (T1, T2, T3); after that each task raises only what it changes; the audits service in T3.

## Risks

| Risk | Mitigation |
|---|---|
| People cannot find a page that moved | Addresses do not change; the palette finds every page by name; the breadcrumb names the area |
| A page is lost from the menu | A2 fallback, and a test that every listed page of every `remote.json` appears in exactly one area |
| Loading checklist versions slows the audit list | One read per distinct version per request; T3 measures the list before and after and records it |
| The new look breaks a screen nobody opened | The full visual suite runs in both themes on T1 before any module task |
| The host grows past its budget | A7; T2 runs the size check |
