# 020. Sign-in page: brand panel beside the form

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 013 (email and password sign-in), 009 (the company sign-in address), 014 (design language) |
| Business spec | Product owner, 23-12-2026, with a screenshot of `/login`: "make more looking, add something left side, right side login form and make it looking good". |
| Rules used | [Screen standards](../../screen-standards.md) 1 (page frame), 7 (devices), 8 (accessibility) |
| Remote / service | `web/host` (sign-in pages) only; no service changes |

## Why

The sign-in page is the first screen anyone sees. Today it is one narrow column floating on an empty dark screen, so it looks unfinished. It should look as considered as the screens behind it.

## What

- **FR-020-01:** On screens 960 pixels wide or more, the sign-in pages are split in two. A brand panel on the left shows the GetAudits mark, a headline, one sentence on what GetAudits does and three short points. The form sits on a raised card on the right.
- **FR-020-02:** The panel describes what the product does today, in plain words, without claims: six points (run audits on any device, act on what fails, see every site at a glance, never miss a round, reports ready to share, build checklists your way), a "How it works" strip of three steps, and a decorative example audit card labelled "Example audit". No customer names, figures, quotes or compliance claims.
- **FR-020-07:** The panel shows a moving picture of people at work: someone walks a site with a tablet and checks an extinguisher, a shelf and the fire exit; a box blocks the exit, so it is marked as a problem until a colleague carries the box away. A caption says the same in words, and a Pause animation button stops it. Under reduced motion nothing moves, there is no button, and the picture shows the finished state (product owner, 25-12-2026: people and animation instead of the audit strip and "One audit, 44 questions", which did not feel right). It replaces the example card of 20-12-2026 and the strip of 023.
- **FR-020-03:** Below 960 pixels the brand panel becomes a compact band above the form, with the mark and the headline only; nothing sticks out past a 360 pixel phone.
- **FR-020-04:** Every page outside the signed-in shell that signs people in uses the same frame: `/login`, `/login/<company code>` and the sign-in callback. The form, its fields, buttons, errors and the copyright stay as they are.
- **FR-020-05:** The card has a heading "Sign in to GetAudits" and a line under it, "Welcome back. Use your work email." (on the company address: "Sign in with what your company offers."). The page title and heading levels stay: one level 1 heading on the page.
- **FR-020-06:** Both themes: the brand panel is navy in light and dark; the card follows the theme. Every text pair passes WCAG AA; the panel's text uses the menu's colour tokens, which already pass on navy.

## Acceptance criteria

- AC-020-01: Given a 1280 pixel wide screen, when `/login` opens, then the brand panel shows on the left and the form card on the right, and axe finds no serious issue in light or dark.
- AC-020-02: Given a 390 pixel wide phone, when `/login` opens, then the band shows above the form and nothing sticks out past the screen.
- AC-020-03: Given the company sign-in address and the callback, when they open, then they show the same frame.
- AC-020-04: Given the existing sign-in tests, when they run, then they pass unchanged: fields, labels, buttons and errors are as before.

## Out of scope

Single sign-on buttons, "forgot password" (Cognito's flow is unchanged), marketing content, pictures of people.

## Open questions

1. Headline wording. Recommended: "Every audit, on record." with the sentence "Run checklists on site, act on what fails and see how every location is doing." The product owner can change the words later without a code change elsewhere.
