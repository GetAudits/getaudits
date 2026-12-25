# 030. A tour of each screen

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option |
| Phase | 9 |
| Depends on | 014 (preferences on a device), 023 (design), 027 (Help) |
| Business spec | Product owner, 25-12-2026: show a person signing in for the first time what each part of a screen is, section by section, with skip and close, on every screen |
| Rules used | Constitution articles 3 and 6 |
| Remote / service | The host only |

## Why

GetAudits has about 80 screens. A new person sees a screen full of controls and has to work out which part does what.

## What

- **FR-030-01:** The first time a person opens a screen, a short tour starts once the screen has loaded. It points at one part at a time and says what the part is for.
- **FR-030-02:** Each stop has Next, Back, Skip and Close. Escape closes it too. Skipping or closing counts as seen, so the tour of that screen does not start again by itself.
- **FR-030-03:** The first tour a person ever sees begins with the parts round every screen: the menu, search, the company and the account.
- **FR-030-04:** "Do not show tours on other screens" turns the automatic tours off.
- **FR-030-05:** "Show me this screen" in the account menu starts the tour of the open screen at any time, also when tours are off.
- **FR-030-06:** Every screen has a tour without anyone writing one: the stops are read from the screen's own title, description, actions, tabs, filters, list and named sections. Screens that need words of their own have them. A tour has at most 8 stops, plus the first four of FR-030-03.
- **FR-030-07:** A part that a person cannot see, for lack of rights or room, has no stop.
- **FR-030-08:** On a phone the card is a sheet at the edge of the screen away from the part it describes.
- **FR-030-09:** What a person has seen is kept for them on the device, like the theme.

## Acceptance criteria

- AC-030-01: Given a person who has never opened a screen, when it has loaded, then its tour starts; when they skip, close or finish it and come back, then it does not.
- AC-030-02: Given a person using only the keyboard or a screen reader, then they can go through the tour and leave it, and focus returns to where it was.
- AC-030-03: Given a screen still loading, or with a dialog open, then the tour waits.
- AC-030-04: Given the production build, then the tour is not in the first load.

## Out of scope

Videos, tasks to complete, and recording who has seen which tour.

## Open questions

1. Should seen tours follow a person to a new device? Recommended: later. It needs a record on the server; until then a new device shows the tours again, and one click turns them off.
