# 030. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |

- **R1. The screens already describe themselves.** The kit gives every screen the same parts under fixed class names: page header with its description, actions, tabs, filter bar, table, pagination and settings sections with their help (`web/packages/ui-kit/src`). Stops can be read from them, so 80 tours do not have to be written and kept up to date.
- **R2. Preferences on a device.** `web/host/src/session/prefs.ts` keeps the theme, density and closed announcements per person (014 plan A5). Seen tours are the same kind of fact.
- **R3. Browser tests.** A tour covers the screen, so it would stop every browser test. `navigator.webdriver` is true in a browser driven by a script (W3C WebDriver); the automatic start leaves such a browser alone.
- **R4. A tour library.** Not needed: the part is one card and one frame, and a library would bring its own styles and focus handling.
