# 026. Tasks

Board: epic #496, feature #682, story #687 (US-026-01), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | The guard in every service (#683) | FR-026-01 to 04, 11; AC-026-01 to 04, 06 | shared `edge.py`, every `app.py`, local stack | A direct call, a copied page and a script are refused; the site works | done |
| T2 | Sign-in limits and the visitor's address (#684) | FR-026-06 to 08; AC-026-05 | platform migration 0022, `sign_in_limits.py` | The 21st attempt is refused | done |
| T3 | File checks (#685) | FR-026-09; AC-026-07 | shared `filecheck.py`, six upload routes | A PDF with a script and a file with a macro are refused | done |
| T4 | The site's side and rollout (#686) | FR-026-01, 05, 08, 10; AC-026-01, 03 | Terraform, runbook, e2e | On dev, the site works and a direct call is refused | done |

## Implementation log

- 25-12-2026: spec, research, plan and tasks written with the code (constitution amendment 1).
- 25-12-2026, T1: a browser test showed that report links in emails were refused, because they do not open from a page of the site; they are now listed with the webhook (FR-026-03).
- 25-12-2026, T3: `visitor_address` moved from the platform to shared, because the guard needs it too.
- 25-12-2026, T4: rolled out on dev in two applies. A direct call, a script through the site and a page from another address each get 403 `not_from_site`; sign-in and sign-up open in a browser without errors.
