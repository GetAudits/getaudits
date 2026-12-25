# 029: plan

No new package.

| Decision | Status |
|---|---|
| Phone layout lives in the kit (`phone.css`), so every module gets it. The breakpoint stays 48rem. | Decided |
| `ReorderList` gets `quiet`: the handle shows on hover and focus, and each item receives its own `moves` for a menu. Other lists keep their arrows. | Decided |
| The kit's row menu is exported and used for every menu in the builder and the checklist library. | Decided |
| The canvas shows one page at a time, so a checklist with many questions stays fast; the outline lists every page and section. Sections out of view are skipped by the browser when it draws (`content-visibility`). | Decided |
| The section in view comes from one scroll listener that runs once per frame. | Decided |
| No service, contract or stored data changes. | Decided |

Tests: kit and parts unit tests, the forms suite, the browser tests for forms, question settings and
every screen at phone, tablet and desktop widths.
