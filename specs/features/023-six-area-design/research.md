# 023. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## Inputs read

- spec.md; the accepted wireframes (24-12-2026); 014, 017 and 018 specs; `specs/screen-standards.md`.
- Code named in the findings below, read at `origin/main` on 24-12-2026.

## Questions to answer

| # | Question | Finding | Source |
|---|---|---|---|
| R1 | Who places a module in the menu today? | `group` in each `remote.json` (`operate`, `setup`, `insights`); pages sit under their module in manifest order. One module cannot spread its pages over two places, yet notifications needs Today and Setup. | `web/remotes/*/remote.json`; `web/host/src/menu/menu.ts` |
| R2 | Could `remote.json` carry the area? | It would be a new key, and the validator refuses unknown keys, so an older host would reject a newer manifest. The order across modules would still have no owner. | `web/packages/host-contract/src/manifest.ts` (`REMOTE_KEYS`, `PAGE_KEYS`) |
| R3 | Which wireframe pages have no menu entry? | All audits, Schedules, Pending approvals, Media gallery, Media reports, Approval workflows, Guides, My requests, My account. Each already has a route except a Guides index: guides open at `get-started/learn/:guide`. | `src/App.tsx` of audits, schedules, workflows, media, forms and the host |
| R4 | What gates those pages? | Media: `media:portal:view`. Workflows: `workflow:portal:view`. Approvals: `approval:portal:view`. | `features.ts` in the media and workflows remotes |
| R5 | Can the audit list give marks without a schema change? | The list query already selects `answers`, and shared code gives the reading order (`walk`), what is shown (`visible_questions`) and what failed (`failed_questions`). The checklist content for each version must be loaded too. | `services/audits/.../routes/audits.py` (`AUDIT_COLUMNS`); `services/shared/.../checklist.py` |
| R6 | Font size | `@fontsource-variable/archivo` 5.3.1, OFL-1.1. The Latin file with weight and width axes is 90,104 bytes (88 KB). Today: Inter 48,368 plus Newsreader 58,084, 106,452 bytes (104 KB). The budget is 110 KB. | package files; `web/budgets.json` |
| R7 | Where is the score ring drawn? | `Instrument` is used in 8 files over analytics, audits and reports. | `grep` for `<Instrument` in `web/remotes` |
| R8 | Which tests touch the menu? | `web/e2e/tests` (`helpers.ts`, `forms`, `menu-role`, `visual`), host `menu` and `prefs` tests, kit `sidebar-014`, `sidebar-017`, `shell`, `responsive-018`, `tokens.contrast`. | `grep` over `web` |
| R9 | Room in the host | 182.9 KB of 184 KB at 017 T3. The menu change must remove about as much as it adds. | 017 Implementation log; `web/budgets.json` |

## Compliance rules touched

| Rule | How |
|---|---|
| Article 3, entitlement on the server | Areas only group and hide; routes and APIs still check (BR-023-01) |
| Article 4, a submitted audit is evidence | `marks` is worked out on read from stored answers; nothing stored changes |
| Article 6, field first | Area bar within thumb reach, 44 px targets, hidden while an audit runs |
| Article 11, boundaries of the build | The host holds the area map; remotes stay independent |
| Article 12, accessible basics | Named landmarks, `aria-current`, text form of the strip, contrast tests, axe |

## Existing code and reuse

`remoteAllowed`, `can` and `activePage` stay. The `Sidebar` parts for folding sections and nested modules are removed once nothing uses them. Every kit component keeps its props; the look changes in `tokens.css` and `kit.css`.
