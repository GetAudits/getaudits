# 032. Research

Facts from this repository on 26-12-2026.

- **R1. No bulk route for locations or people.** `services/platform/openapi.json` has only single record routes. Checklists have `POST /checklists/bulk` (FR-003-04) and schedules an all or none import.
- **R2. Location rules** are in `routes/locations.py` `update_location`: access to the row, an active company, a hierarchy node that exists, tag labels, and one activity row.
- **R3. People rules** are in `routes/users.py` `update_user`: the Owner's role and licence are locked, the role must match the licence, a seat must be free, no reporting loop, active locations only.
- **R4. Restore.** Users can be restored after archiving; locations cannot (`openapi.json` has no such route).
- **R5. Lists** already take search and filters on the server, so "everything that matches" can use the same query instead of sending ids.
- **R6. Bulk invite from a file** was left out in 002 (Q12) until a file format is agreed. It stays out.
