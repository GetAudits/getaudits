# 025. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

- **R1. What a person may open.** `useMenu` and `buildAreas` (`web/host/src/menu`) already filter modules and pages by licence, rights and owner. The page uses the same result, so it cannot differ from the menu.
- **R2. The logo.** `AreaMenu` in the kit draws `BrandMark` as plain text, hidden at 48rem and below.
- **R3. The strip.** `GET /api/audits/audits` returns `marks` per audit and takes `status=submitted`, `sort=updatedAt`, `size=1`. The sign-in page already draws an example strip.
- **R4. Size.** The host's first load is within 1 KB of its budget, so the page is its own chunk, like My account.
