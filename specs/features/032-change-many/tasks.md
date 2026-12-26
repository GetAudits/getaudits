# 032. Tasks

Board: epic #496, feature #730, stories #731 (US-032-01) and #732 (US-032-02), tasks below.

| # | Task | FR / AC | Files | Done when | Status |
|---|---|---|---|---|---|
| T1 | Check and apply on the server (#733) | FR-032-02 to 06, 09; AC-032-01 to 03, 06 to 09 | platform migration, `bulk.py`, `routes/bulk.py`, `routes/locations.py`, `routes/users.py` | Single and many edits share their rules, the cross-tenant test passes, and 500 records are measured | todo |
| T2 | Undo and past changes on the server (#734) | FR-032-07 to 09; AC-032-04 to 06 | `routes/bulk.py` | A change is undone within 24 hours, leaving later edits alone | todo |
| T3 | Choose, change and check screens (#735) | FR-032-01 to 03, 05, 06, 10 | `ui-kit` `DataTable`; `configuration` Locations and Users | Many are changed from both lists at phone and desktop width | todo |
| T4 | Past changes screen and browser tests (#736) | FR-032-07, 08, 10 | `configuration`; `web/e2e` | A browser test changes many, finds the change and undoes it | todo |

## Implementation log

