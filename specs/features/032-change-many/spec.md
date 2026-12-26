# 032. Change many at once

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1); open questions take the recommended option |
| Phase | 10 |
| Depends on | 001 (locations), 002 (people, roles, licences), 008 (activity log), 024 (Add in place), 029 (phone) |
| Business spec | Product owner, 25-12-2026: what a large organisation needs. Wireframe `bulk` |
| Rules used | Constitution articles 2, 3 and 5 |
| Remote / service | `configuration`, platform service |

## Why

A reorganisation can touch hundreds of locations and people. Today each one is opened, changed and saved by hand, which is slow, and a mistake repeated 200 times is as slow to put right.

## What

- **FR-032-01:** On Locations and on Users, people who may edit them can tick records, tick the whole page, or choose everything the current search and filters match, and then choose Change.
- **FR-032-02:** For locations the change is one or more of: add tags, remove tags, place in the hierarchy, time zone. For people: role with licence, reports to, add or remove responsible locations, add tags, remove tags.
- **FR-032-03:** Before anything is saved, a check shows how many will change, how many already have the value, and how many cannot change, with now, after and the reason for each record.
- **FR-032-04:** Every record passes the same rules as when it is edited alone: the person's access to it, licence seats, the role and licence matching, the Owner's locked role, and reporting lines without a loop. Seats are counted for the whole change, not one person at a time.
- **FR-032-05:** Applying changes the records that can change and leaves the rest, in one step: either all of them are saved or none. The server checks everything again when it applies. A record edited by someone else since the check is left alone and reported.
- **FR-032-06:** One change covers at most 500 records. Above that the screen says so and asks for a narrower choice.
- **FR-032-07:** For 24 hours the person who made a change, or an Owner, can undo it. Undo passes the same checks, and leaves alone any record whose value has changed again since, and says which.
- **FR-032-08:** Past changes lists each one with who, when, what and how many, and opens to its records.
- **FR-032-09:** The activity log of each record shows the change as if it was made alone, with a mark of which change it belonged to. Undo is logged the same way.
- **FR-032-10:** On a phone the same steps fill the screen one at a time.

## Acceptance criteria

- AC-032-01: Given 3 locations, one of them outside the person's access, when they check a change by naming all three, then the third is reported as not found, with nothing about it, and the others are ready.
- AC-032-02: Given 2 free Full seats and 3 people moving to Full, when the change is checked, then two are ready and the third says there is no seat left.
- AC-032-03: Given a checked change, when one record is edited by someone else before Apply, then that one is left alone and reported and the rest are saved.
- AC-032-04: Given an applied change, when it is undone, then each record has its earlier value, except those changed again since.
- AC-032-05: Given a change older than 24 hours, then it cannot be undone.
- AC-032-06: Given a person in tenant A, then no change of tenant B can be read, applied or undone.
- AC-032-07: Given the Owner among the chosen people, when the change sets a role, then the Owner is reported as locked.
- AC-032-08: Given a change applied twice, for example by a double click, then it is saved once.
- AC-032-09: Given 500 locations, then the check and Apply each answer in under 10 seconds.

## Out of scope

Schedules (their own service, a later part of this feature), archiving many, changing many from a file, and moving locations between companies.

## Open questions

1. Should many be archived at once? Recommended: not yet. An archived location has no restore today, so it could not be undone.
2. Should a big change need a second person's approval? Recommended: no to start; the check, the log and undo cover it.
3. Is 500 enough? Recommended: yes to start. It keeps one change in one step inside the 29 second limit of the API; more needs a background job.
