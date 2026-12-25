# 024. Add it where you need it

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option and are listed at the end for the product owner's later review |
| Phase | 9 |
| Depends on | 002 (locations, departments, tags, custom fields), 003 (checklists), 005 (starting audits), 008 (templates), 009 (people seen, group audits) |
| Business spec | Product owner, 25-12-2026, with a picture of Start a new audit showing no locations and no checklists: people should not have to go and find another screen to create the missing value; offer it right there, the same way across the application |
| Rules used | [Screen standards](../../screen-standards.md) 7 (devices), 8 (accessibility) |
| Remote / service | `web/packages/ui-parts` (the add button), `web/remotes/configuration` and `web/remotes/forms` (the dialogs), `audits`, `schedules` and `actions` remotes (where they are used). No service changes |

## Why

A form that picks from another list is a dead end when that list is empty or lacks the one you need. Today the person leaves, finds the right screen, creates the item, comes back and starts again.

## What

- **FR-024-01:** Beside each pick in the table below there is an Add button, whether the list is empty or not. It opens the same create form its own screen uses, in a dialog over the page. Nothing typed on the page is lost.
- **FR-024-02:** After saving, the dialog closes, the list is read again and the new item is chosen.
- **FR-024-03:** The button shows only to people who may create that kind of item. Without the right, an empty list says to ask an administrator.
- **FR-024-04:** When the dialog cannot be loaded, the page says so and keeps working.
- **FR-024-05:** Add checklist lists the ready made templates with a search. Choosing one and giving it a name makes the checklist and publishes it, so it can be used at once. A link opens the checklist builder in a new tab for a checklist of your own.
- **FR-024-06:** A new checklist reaches the audits service through an event, up to about a minute later. Until then the page says it is getting ready, and it chooses the checklist when it arrives.
- **FR-024-07:** A search that finds nothing says so, and is not described as an empty list.

| Page or form | What can be added there |
|---|---|
| Start a new audit | Location, checklist, person seen |
| Start a group audit | Location, group audit, person seen |
| New schedule | Location, checklist |
| Raise action | Location |
| Checklist details (new checklist, use a template) | Tag, department |
| Question settings in the checklist builder | Tag |
| Checklist builder, bulk assign | Department |
| Association | Location, custom field, department |
| Location | Tag, hierarchy node |
| Department, person, hierarchy node, access policy | Tag; a hierarchy node also offers its type |
| Assignee rule | Location, checklist |
| Task schedule for actions | Location |
| Action configuration | Department, checklist, custom field |
| Broadcast | Location |
| Distribution rule | Checklist, location |
| Custom notification | Checklist, location, department |
| Approval workflow | Location, checklist, department |

- **FR-024-09:** A tag or department typed in a box that is not in the list stays typed, the message names it, and the Add button offers to create it under that name.
- **FR-024-08:** Empty lists elsewhere that a start or a create would fill offer that step as a link (All audits: Start audit).

## Acceptance criteria

- AC-024-01: Given a company with no locations, when someone who may create locations presses Add location on Start a new audit and saves, then the new location is chosen and the date is today there.
- AC-024-02: Given no published checklist, when they add one from a template, then it is published, and chosen once audits has it.
- AC-024-03: Given someone who may not create locations, then there is no Add location button and the empty list says to ask an administrator.
- AC-024-04: Given a half filled schedule, when a location is added from it, then what was filled in is still there and the location is ticked.
- AC-024-05: Given the dialog cannot be loaded, then the page shows a message and the rest of the form still works.

- AC-024-06: Given someone types a tag that does not exist, when they press Add tag and save, then the tag is chosen on the form and nothing else on it changed.

## Out of scope

Adding people, roles or permissions in place: they give access, so they stay on their own screens. Adding a company from the location form: a new company is not in anybody's access until it is granted. Filters on list pages: they choose from what exists. Building a checklist's questions in a dialog.

## Open questions

1. Publish a template's checklist at once? Recommended: yes, because the person needs it now and can edit it later in the builder.
