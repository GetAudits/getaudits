# 032. Tasks

Board: epic #496, feature #730, stories #731 (US-032-01) and #732 (US-032-02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Check and apply on the server (#733) | FR-032-02 to 06, 09; AC-032-01 to 03, 06 to 09 | platform migration, `bulk.py`, `routes/bulk.py`, `routes/locations.py`, `routes/users.py` | Single and many edits share their rules, the cross-tenant test passes, and 500 records are measured | done |
| T2 | Undo and past changes on the server (#734) | FR-032-07 to 09; AC-032-04 to 06 | `routes/bulk.py` | A change is undone within 24 hours, leaving later edits alone | done |
| T3 | Choose, change and check screens (#735) | FR-032-01 to 03, 05, 06, 10 | `ui-kit` `DataTable`; `configuration` Locations and Users | Many are changed from both lists at phone and desktop width | done |
| T4 | Past changes screen and browser tests (#736) | FR-032-07, 08, 10 | `configuration`; `web/e2e` | A browser test changes many, finds the change and undoes it | done |

## Implementation log

- T1: writes go to the database together in pipelines. One trip for each took 4.3 seconds for 500 records on a local database; together they take 0.6.
- T1: an archived record is refused, though a single edit allows it, because the lists choose from records in use.
- T1: only the person who made the check can apply it; an Owner can undo anyone's.
- T2: someone who had no role before a change keeps the new one when it is undone, with the reason, because a single edit cannot take a role away either.
- T3: the Users list gained a Role filter (#742) while this was built. Choosing everyone that matches sends it too, so a change never covers people the list does not show.
- T3: a paged table that leaves out its page size now uses 20; before, it could have asked for pages of none.
- T4: Past changes is in the Setup area of the menu.
