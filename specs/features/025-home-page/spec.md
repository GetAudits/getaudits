# 025. Home page: every screen by area

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 023 (areas, audit strip) |
| Business spec | Product owner, 25-12-2026, with a picture of the wireframe index: clicking the GetAudits icon should land on a page like it |
| Rules used | [Screen standards](../../screen-standards.md) 7 (devices), 8 (accessibility) |
| Remote / service | `web/host`, `web/packages/ui-kit` (the logo in the menu). No service changes |

## Why

The logo in the menu does nothing today, and no single page shows everything GetAudits offers. A new person has to open each area to learn what is in it.

## What

- **FR-025-01:** The GetAudits logo in the menu is a link to the home page, `/home`. On a phone, where the menu is a bar at the bottom, the shield at the start of the header is that link.
- **FR-025-02:** The home page lists the six areas in menu order. Each has its name, the number of screens, and a link to every screen with one line on what it is for.
- **FR-025-03:** It lists only what the person may open, by the same rules as the menu. An area with nothing to open is left out.
- **FR-025-04:** Under Audits it also offers Start an audit, Start a group audit and New schedule to people who may do them.
- **FR-025-05:** At the top is one large audit strip: the latest submitted audit the person may see, with its checklist, location and date, linking to it. When there is none, or it cannot be read, the strip is an example and says so.
- **FR-025-06:** A key names the marks: passed, failed, not applicable.
- **FR-025-07:** Where people land after signing in does not change (015 FR-015-01).

## Acceptance criteria

- AC-025-01: Given any page, when the logo is pressed, then `/home` opens with every area the menu shows and every screen in it.
- AC-025-02: Given someone who may only open schedules, then only Today and Audits show, and Start an audit does not.
- AC-025-03: Given a submitted audit, then the strip is drawn from its answers and links to it; given none, the page says the strip is an example.
- AC-025-04: Given a phone, a tablet or a desktop, in light or dark, then nothing scrolls sideways and the page passes the accessibility check.

## Out of scope

Changing the landing page after sign in. The wireframe's "Getting in" group: those screens are for people who are signed out.

## Open questions

1. Should people also land here after signing in? Recommended: no, the Brief shows what needs them today.
