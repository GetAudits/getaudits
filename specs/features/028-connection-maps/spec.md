# 028. Maps that show how things connect

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 002 (hierarchy), 003 (question conditions), 004 (schedules), 007 (distribution rules), 009 (approval workflows), 023 (design) |
| Business spec | Product owner, 25-12-2026: consider d3 and jsPlumb for workflows, templates and other places where things connect |
| Rules used | Constitution articles 2, 3 and 6 |
| Remote / service | Remotes `forms`, `workflows`, `configuration`; shared `ui-parts`; a filter in `schedules`, `audits`, `workflows`, `notifications` |

## Why

A checklist is started by schedules, checked by an approval, sent by a report rule and followed up by an action rule. Each lives on its own page, so nobody can see what a change to a checklist will affect. Question conditions and approval levels have the same problem on a smaller scale: a person has to build the picture in their head.

## Conclusion on the libraries

Use one small module of d3, `d3-shape`, to draw curves. (`d3-hierarchy` was planned too; the build did not need it.) Do not use jsPlumb, and do not use all of d3. The reasons are in [research.md](research.md).

## What

- **FR-028-01:** A map shows boxes in columns and lines between them. Boxes are real buttons: they work with the keyboard and a screen reader, and each says what it is without the line.
- **FR-028-02:** Choosing a box highlights its lines and opens its details beside or below the map, with a link to its own page.
- **FR-028-03:** Every map has "Read it as a list", which says the same in sentences.
- **FR-028-04:** On a phone the columns stack and the lines run downwards. The page never scrolls sideways.
- **FR-028-05:** A map shows only what the person may see. When something is hidden, it says how many, not what.
- **FR-028-06:** Where a checklist is used: what starts it (schedules, group audits), and what follows when it is submitted (approval, report emails, who gets the actions). It is reached from the checklist list and the builder, and shown before publishing a new version.
- **FR-028-07:** An approval workflow can be viewed and edited as a map: choose a level to change it, add one, or move one. It saves the same record as the form.
- **FR-028-08:** Question logic: which answers bring up which question. A question that can never show is marked, with the reason.
- **FR-028-09:** The location hierarchy can be shown as a chart. Large trees open one branch at a time.
- **FR-028-10:** A map with more than 60 boxes groups the rest under "and 24 more", which opens the filtered list.

## Acceptance criteria

- AC-028-01: Given a map, when a person uses only the keyboard, then they can reach each box, open its details and follow its link.
- AC-028-02: Given a checklist used by two schedules and one approval, then its map shows those three and nothing of another organisation.
- AC-028-03: Given a person who may not see schedules, then the map says that some are hidden and does not name them.
- AC-028-04: Given a workflow changed on the map, then the form shows the same change, and the other way round.
- AC-028-05: Given a question whose condition can no longer be true, then the logic map marks it and says why.
- AC-028-06: Given a hierarchy of 2,000 places, then the chart opens within a second on a laptop.
- AC-028-07: Given a phone 360 pixels wide, then no map makes the page scroll sideways.
- AC-028-08: Given the production build, then the map part is under 30 KB and is not in the first load.

## Out of scope

Drawing lines freely by dragging. Branching approval workflows (a level that leads to different levels): the workflow record is an ordered list today.

## Open questions

1. Should approval workflows be able to branch? Recommended: not yet. If customers ask, that is a change to the workflow record first, and React Flow is then the library to consider.
2. Should maps be printable? Recommended: later; the list version prints today.
