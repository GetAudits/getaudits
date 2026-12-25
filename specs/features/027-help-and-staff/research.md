# 027. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

- **R1. Reading across tenants.** Every tenant table has forced row-level security, so the application role cannot list customers. The trial reminders (022) already use a `SECURITY DEFINER` function owned by a role that cannot sign in, which returns only the columns it names. The same pattern fits here.
- **R2. Changing one customer.** A normal tenant transaction set to that customer keeps row-level security and the activity log as they are. No wider right is needed.
- **R3. Showing and hiding pages.** The menu and the remotes read features from `/me`, and hold no list of people. A `feat:staff` feature given only to staff hides the area; the server decides again on each call.
- **R4. Email.** The shared mail transport sends the answer. Without a sender address nothing is sent, and the request in the app still holds the answer.
- **R5. Where a person was.** The host knows the current address, so its Help link can pass it on.
- **R6. Plans.** Plans, licences and expiry are in the platform schema (009, 022), so the staff routes belong in that service. A new service would need to read another service's schema, which the constitution forbids.
