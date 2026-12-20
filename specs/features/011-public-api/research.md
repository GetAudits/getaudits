# 011. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 011 Public API |

## Inputs read

- Demo portal mapping `operations-tasks-and-actions-api-and-webhooks-coming-soon` (through the demo digest, interface text only): API keys table (Name, Created, Last used, Status, Copy) and webhooks table (URL, Events, Status, Last delivery, Send test). No endpoint list, limits or key format is recorded; everything else in the spec is new design.
- The live portal recording shows no public API screens.
- ADR-002 (each service owns its schema), ADR-005 (access grants), 002 spec (users, seats, invitations, locations, departments), 004 spec (schedule shape and checks), 005 spec (audit answers), 006 spec (actions, routing, notifications), 007 plan (analytics facts), 009 spec group 7 (webhooks).
- `infra/stacks/service.py`: every service is served today by an API Gateway HTTP API in front of one Lambda function.

## Questions to answer

| # | Question | Answer | Source |
|---|---|---|---|
| R1 | Which areas does the product owner want? | All four: reporting, data sync, actions, schedules. | Product owner, 20-12-2026 |
| R2 | Can the existing HTTP APIs enforce per key limits? | No: usage plans and API keys are a REST API feature ("Usage plans and API keys for REST APIs in API Gateway"), so the public API needs its own REST API. Plan throttling and quotas "are not hard limits, and are applied on a best-effort basis", and AWS advises not to use API keys for authentication or authorization; a Lambda authorizer decides access. Confirmed in T1, 21-12-2026. | AWS API Gateway developer guide, "Usage plans and API keys for REST APIs in API Gateway" |
| R3 | Can a Lambda authorizer tie a request to a usage plan? | Yes: with the API key source set to `AUTHORIZER`, "the Lambda authorizer function must return one of the usage plan's API keys as the `usageIdentifierKey` property value", so customers send only their bearer key. API key values are 20 to 128 alphanumeric characters and must be unique. Confirmed in T1, 21-12-2026. | AWS API Gateway developer guide, "Choose an API key source", "Output from an API Gateway Lambda authorizer", "Usage plans and API keys" |
| R4 | How do services trust the caller? | The authorizer (platform) mints the same 5 minute access grant the host uses (ADR-005) with actions from the key's permissions and scope from the key's companies and locations, and passes it to the target integration as `X-Access-Grant`; services keep one access check. | ADR-005; 001 plan access grant |
| R5 | How are keys stored? | A random 32 byte secret, shown once; only a SHA-256 hash is stored, with a short visible prefix for lookup. A fast hash is enough because the secret is random and long (no dictionary attack). | Design; same reasoning as 006 assignee links |
| R6 | Which records already have a natural external key? | None: locations have a code (unique per company), users an email, departments a name. Customers need their own id, so an `external_id` column is added. | 002 data model |
| R7 | Where do the reporting figures live? | Audit headers and answers in audits (005); action facts and schedule completion counts in analytics (007 T9 to T12). | 005 and 007 plans |

## Not found in the recordings

Endpoints, key format, permissions, limits, versioning and paging are not recorded anywhere; the spec designs them.
