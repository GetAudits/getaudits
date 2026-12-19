# 003. Research

RPI phase 1. Facts with sources for spec.md. No code.

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Feature | 003 Forms: checklists and the template builder |

## Inputs read

- Live portal mappings: `screens/output-live/mapping/operations-audits-and-inspections-template-builder.json` (library: tiles, tabs, filter Published and Draft, sort Recently updated, Most used, Name, bulk select with Publish, Unpublish, Assign to Department, Archive Selected; list columns Checklist, Department, Owner, Status, Questions, Sections, Audits, Updated; row menu Edit, Archive; Preview overlay "Preview only, questions are read-only", "Draft v1"), `not-in-menu-form-build.json` (builder: Outline and Settings, status DRAFT, View with Expand All and Collapse All, Filter with Response Types, Mandatory, Action Plan, Bulk Edit, Archive, Add Page, palette BASIC FIELDS and FAVOURITES, Preview tab "MOBILE PREVIEW", each field type's settings dialog), `not-in-menu-checklist.json`, `not-in-menu-checklist-add.json`, `opened-from-a-screen-checklist-edit-*.json` (Checklist Name and Description required, Tag picker "Choose tags to categorize this item", tabs Checklists and Deleted/Archived).
- Live API shapes (field names and types only): `screens/output-live/api/*form-api-forms.json` (`id`, `formName`, `formCode`, `status`, `version`, `publishedVersion`, `createdAt`, `questionCount`, `sectionCount`), `*form-api-forms-id.json` (`layoutVersion`, `layoutStatus`, `layoutStructure.scoringType`, pages under `P`), `*form-api-field-types.json` (ten active codes: `datetime`, `dropdown`, `email`, `multiple-choice`, `number`, `phone`, `rating`, `slider`, `text`, `single-choice`, with `configSchema` keys `includeTime`, `placeholder`, `allowOther`, `max`, `style`, `min`, `step`, `maxLength`), `*form-api-favourites.json` (list), `*platform-checklists-enriched.json` (`id`, `name`, `description`, `status`, `tags`, `department`, `departments`).
- Demo portal: `screens/output-demo/mapping/operations-audits-and-inspections-template-builder.json` (filters Checklist, Department, Owner, Status, Report template; Create with AI and Convert Document marked "Coming soon"; Browse template library; Import; Start audit).
- The form builder recording (older admin builder, 228 screens) and its `form-builder-palette.json`: sections and "+ Add Sub-Section", "+ Add Question", answers shown with scores ("Yes (1)", "No (0)", "N/A (1)"), "Select Failed Choice", Mandatory, Default Comments with "Add Default Comment", "Hyperlink (0/5)", "Select Color: Custom color", question menu Copy, Conditional Question, Delete, Duplicate, template menu Clone. Palette also lists Temperature, Image, Checkbox, Text Only, Button, Group.
- Reference build notes: `specs/portal-app/features/006-live-template-builder/spec.md` in the reference repository (palette from active field types).
- This repository: `services/shared/src/getaudits_shared/auth.py` (PyJWT with `PyJWKClient`), `services/shared/pyproject.toml` (`pyjwt[crypto]`), 002 `features.py` (`feat:checklists` row, coming soon), 002 plan A15 (checklist ids without database links), `specs/architecture-decisions.md` ADR-002 rules 1 to 5.

## Questions to answer

| # | Question | Answer | Source | Confidence |
|---|---|---|---|---|
| R1 | Which field types and settings? | Ten active types with the settings in spec FR-003-14; settings dialog contents recorded per type (date format choices, number formats Integer, Decimal, Currency, Percentage with unit and default, phone default country code, rating styles Stars, Faces, Thumbs, Numeric, Hearts with scales 3, 5, 10 and labels, slider min, max, step, unit, default, text short or long with default text, single choice Button or Radio, multiple choice min and max selections). | live `not-in-menu-form-build.json` actions; live field-types API | High |
| R2 | How are answers scored and failed? | Each option carries a score shown in brackets; N/A is an option; one or more answers can be marked failed; options can require a photo or a comment; presets Yes / No / N/A, Acceptable / Unacceptable / N/A, Compliant / Low / Medium / High, 1 to 5. The live API names a form-level `scoringType`; its values were not captured. The admin recording shows N/A with a score; this build excludes N/A from scoring (spec BR-003-04), which is the common reading of "not applicable". | form builder recording; live builder dialogs; live forms-id API | Medium (scoring formula not recorded; BR-003-04 is the plan's choice) |
| R3 | Versions and publishing | Forms carry `version` and `publishedVersion`; layouts carry `layoutVersion` and `layoutStatus`; the preview reads "Draft v1"; bulk select offers Publish Selected and Unpublish Selected. | live forms and forms-id APIs; library mapping | High for fields; Medium for exact draft rules |
| R4 | Conditional questions | The admin builder offers "Conditional Question" in a question's menu. The recorded condition editor was not captured. | form builder recording | Low for editor details; spec FR-003-16 defines the rule |
| R5 | Checklists versus forms | The live portal keeps a checklist list in the platform API and forms (layouts) in the form API, with separate screens. Product.md assigns checklists to the Forms module. | live mappings and APIs; product.md | High |
| R6 | How can a second service check access held by the platform? | ADR-002 forbids reading another schema and forbids call chains during changes. A signed, short-lived grant issued by the owner of access data and verified locally by each service meets both rules. PyJWT (already a dependency with `[crypto]`) signs and verifies ES256. In AWS, a KMS asymmetric key (key spec `ECC_NIST_P256`, usage `SIGN_VERIFY`, algorithm `ECDSA_SHA_256`) keeps the private key out of the service; KMS returns DER-encoded ECDSA signatures, which JWT ES256 needs as raw r and s, converted with `cryptography`'s `decode_dss_signature`. Other services verify with the public key served as a JWKS by the platform service, the same way they verify Cognito tokens. | ADR-002; AWS KMS Sign API and key spec documentation; RFC 7518 section 3.4 (ES256 signature format); PyJWT docs | High for the format; behaviour in AWS not run (AWS-only check) |
| R7 | Licence ceilings for checklists | The "Learn about licence tiers" prose says Lite runs audits and Guest views; 002 placed Lite at Edit for "Checklists and audits" because execution and building shared one recorded key. Splitting execution into its own row in 005 lets building stay administrator-only. | 002 research R1; spec Q3 | Medium |

## Compliance rules touched

| Rule ID | Finding | Proposed status | Needs CA sign-off |
|---|---|---|---|
| none | Checklists hold no personal data beyond user ids of authors. Checklist content may later name statutory items; this feature stores text only and makes no compliance claim. | n/a | no |

## Existing code and reuse

- Shared package: token verification, tenant transaction, error shape, pagination (`getaudits_shared`), reused by the new service.
- Service template `services/_template` and remote template `web/remotes/_template` (001 T25), copied per README "Start a new module".
- UI kit: DataTable, FilterBar, SearchBox, dialogs, TagField, TreeView, Stepper, tabs; the builder needs new kit parts for drag-and-drop with keyboard moves (no drag-and-drop package is named in any plan; built on native pointer events and buttons).
- Platform: entitlement resolver and capsules (checklist ids already in the capsule shape), feature catalogue, activity log pattern.

## Options considered

| Topic | Options | Chosen |
|---|---|---|
| Access in module services | (a) call the platform on each request; (b) copy access data into each service through the outbox; (c) signed access grant | (c): no call chain, no new queue, minutes of staleness bounded by the grant's lifetime (5 minutes). (b) is the long-term path if grants grow too large; recorded as a risk. |
| Draft storage | (a) normalised tables per page, section, question; (b) one JSON document per version validated by a schema | (b): the builder edits a tree, versions copy whole, and published versions are frozen by a trigger. Counts and maximum score are stored next to it for lists. |
| Drag and drop | (a) add a drag-and-drop package; (b) native pointer events plus keyboard buttons | (b): no new package, and keyboard moves are needed for accessibility anyway. |

## Deferred

- Question reference images (005, with uploads).
- Most used sort (005, counts audits).
- Action plan filter (006).

## Gate checklist

- [x] Every spec requirement has a source or is marked as this build's choice.
- [x] No recorded values copied (only field names, labels and types).
- [x] Packages: none new for Python (`pyjwt[crypto]` and `boto3` exist in the workspace; `boto3` added to the forms service is not needed); none new for the web.
