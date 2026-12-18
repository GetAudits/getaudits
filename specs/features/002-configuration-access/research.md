# 002. Research

RPI phase 1. Find facts; make no design decisions beyond choosing between documented options. Write "not verified" for anything you could not confirm. Never cite a source you did not read.

Status: seeded by the spec phase (Draft). Not started.

## Inputs read

- spec.md (Draft, 18-12-2026)
- constitution.md
- Code: to be listed by the researcher (start with `services/platform`, `services/shared/src/getaudits_shared/entitlements*`, `web/remotes/configuration`)
- External: to be listed by the researcher

## Questions to answer

| # | Question | Why it matters (FR / rule) | Answer | Source | Confidence |
|---|---|---|---|---|---|
| R1 | The full Feature access matrix: every row (module or menu item), its levels, its extra capabilities, and the most each licence tier allows per row. Compile from the live New Permission screen, the recorded `policies` map keys and the demo permissions page, and list gaps for the product owner. | FR-002-23, FR-002-24 | | | |
| R2 | How the 001 `policy_payload` (plan A19: `feature -> actionScopes -> action -> {hierarchyPaths, tags, exactEntityIds, departments}`) maps to per-row levels and capabilities, and whether existing system policies need a data migration. | FR-002-23, FR-002-26 | | | |
| R3 | Inviting through Amazon Cognito: which API creates the user and sends the invitation, what the invitation contains, how a resend works, and how the first sign-in is detected to move Invited to Active. | FR-002-07, AC-002-01, AC-002-03 | | | |
| R4 | Stopping sign-in on archive and on expiry: disabling the Cognito user, refusing tokens already issued (the API must refuse at once, not when the token expires), and whether expiry needs a scheduled job or a check on each request. | FR-002-10, FR-002-11, AC-002-05 | | | |
| R5 | Recording "Last active": Cognito post-authentication trigger, the `/me` call, or both; cost and accuracy of each. | FR-002-15 | | | |
| R6 | The platform service needs an AWS SDK to call Cognito (R3, R4). Which package and version, and whether this is the same decision as plan A28 in 001 (`boto3` for reading secrets). Needs product owner approval before planning. | FR-002-07, CLAUDE.md package rule | | | |
| R7 | Grant ceiling: an algorithm that compares a requested permission set, role assignment or licence change with the caller's effective access, per company, including dynamic selections ("everything it currently includes is inside the caller's data"). Test cases from the demo developer notes. | FR-002-27, FR-002-28, AC-002-11, AC-002-12 | | | |
| R8 | Dynamic selections (all, company, tag, department, hierarchy node) evaluated at check time: query cost on lists of thousands of locations, and indexes needed. | FR-002-25, AC-002-13 | | | |
| R9 | Tags in 001 are free text (`tags text[]` on locations, users, hierarchy nodes). How to move to managed categories and tags without losing existing values, and what the recorded API returns for tags (strings or ids). | FR-002-34 to FR-002-36 | | | |
| R10 | Department icons: the built-in icon set recorded, and where uploaded images are stored (size and type limits, S3 in the base stack). | FR-002-31 | | | |
| R11 | Checklist references before 003 exists: how departments, associations and permission sets hold checklist ids now and are checked later, without reading the form service's schema (Q1). | Q1, Article 11 | | | |
| R12 | Preview access: the recorded comparison layout and masking, and how to compute effective access for up to 5 users at once within the response time budget. | FR-002-29 | | | |
| R13 | Hierarchy editing: what the live and demo portals record for creating types and nodes, moving nodes, and the analytics spine flag. | FR-002-44, Q7 | | | |
| R14 | For each spec clarification Q1 to Q13: any further evidence in the recordings for or against the recommendation. | spec Open questions | | | |

## Compliance rules touched

| Rule ID | Finding | Proposed status | Needs CA sign-off |
|---|---|---|---|
| none | No statutory rule is used. Personal data (names, emails, mobile numbers) falls under constitution Article 10 and product.md NFR-06. | | |

## Existing code and reuse

To be filled by the researcher. Expected starting points: the 001 entitlement resolver and its test table, the platform service routes and repositories for users, roles and policies, the configuration remote's list hook and forms, and the UI kit's data table, filter bar and dialogs.

## Options considered

| Decision | Options | Recommendation | Reason |
|---|---|---|---|

## Clarifications resolved in spec.md

| Marker | Resolution | Decided by |
|---|---|---|

## Deferred

## Gate checklist

- [ ] Every [NEEDS CLARIFICATION] in spec.md is resolved or listed under Deferred
- [ ] Every rule used has a finding and a proposed status
- [ ] No invented citations
