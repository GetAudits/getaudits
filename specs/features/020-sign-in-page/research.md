# 020. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

## R1. What renders the sign-in pages today

`web/host/src/shell/signIn.tsx` has `LoginPage`, `TenantLoginPage` and `CallbackPage`. Each wraps its content in `Centered` (`web/host/src/shell/Centered.tsx`): the brand mark, the content and the copyright in one centred column (`.ga-centered` in `web/host/src/host.css`). `Centered` is also used by the account, assignee and error pages, which stay as they are.

## R2. What the frame can be built from

The kit already has `BrandMark`, `Copyright` and `Icon` (`clipboard`, `shield`, `chart` among its names). The menu's tokens (`--ga-color-sidebar-bg`, `-text`, `-muted`, `-accent`, `-rule`) are navy in both themes, and the 014 contrast test already checks their pairs. `--ga-shadow-raised`, `--ga-radius-lg` and the type scale cover the card. No new token, package or image is needed.

## R3. Size

The sign-in pages are in their own chunk, loaded only when someone is signed out (comment in `signIn.tsx`), so the frame's code does not add to the host's first load. Its CSS must load with that chunk too: in `host.css` it put the host's first load 1.2 KB over its 184 KB budget, so it lives in `signIn.css`, imported by the frame (183.8 KB after).

## R4. Existing checks

`web/host/tests/app.test.tsx`, `signInPassword.test.tsx` and `signIn009.test.tsx` find the heading, labels and buttons by role; the frame keeps them. The visual suite shoots the sign-in page at 1280 pixels in light and dark (`web/e2e/tests/visual.spec.ts`), and the 018 width sweep covers 360 to 1920 pixels for other screens.
