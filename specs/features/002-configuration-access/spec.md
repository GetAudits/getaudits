# 002. Configuration: people, access and setup data

| | |
|---|---|
| Status | Draft |
| Phase | 1 |
| Depends on | 001 (host, UI kit, configuration remote, platform service, entitlement resolver). Checklist-linked parts also depend on 003 (see Open questions, Q1). |
| Business spec | [product.md](../../product.md) Configuration module. Recorded screens (live portal): `screens/output-live/mapping/configuration-departments.json`, `not-in-menu-department-add.json`, `configuration-tags.json`, `configuration-custom-fields.json`, `configuration-associations.json`, `not-in-menu-associations-add.json`, `not-in-menu-hierarchy.json`, `configuration-users.json`, `configuration-roles.json`, `not-in-menu-roles-new.json`, `configuration-permissions.json`, `not-in-menu-configuration-policies-new.json`. Demo portal with developer notes: `screens/output-demo/pages/configuration-departments.json`, `configuration-tags.json`, `configuration-custom-fields.json`, `configuration-association.json`, `configuration-users.json`, `configuration-roles.json`, `configuration-permissions.json`. Older admin portal (admin recording, `screens/` folder of that recording): `users-add-new-user.json`, `users-edit-user.json`, `route-tags-add-tag-category.json`, `sub-customfields-addcustomfield.json`, `sub-roles-addroles.json`. |
| Rules used | none |
| Remote / service | web/remotes/configuration; services/platform |

## Why

An organisation cannot run audits until it has said who works for it, what each person may do, and how its sites and checklists are grouped. Feature 001 built companies and locations and enough of users, roles and policies to sign in. This feature gives administrators the screens to manage the rest themselves: invite people and set their licence, build roles and permission sets that decide which modules, actions and data each person reaches, and set up the departments, tags, hierarchy, custom fields and associations that the forms, schedules, audits and analytics features rely on. If permissions are wrong, people either see data they should not or cannot do their work, so the rules that limit access are enforced on the server and tested.

## Users and goals

| Persona | Goal |
|---|---|
| Owner (one per tenant) | Holds unrestricted access; cannot lose it by mistake |
| Administrator | Invite people, give them the right licence and role, build permission sets, and set up departments, tags, hierarchy, custom fields and associations |
| Limited administrator (for example, one company only) | Manage people and access within their own access, never beyond it |
| Auditor, guest | Receive exactly the access their role grants, and no more |

## User stories

- **US-002-01** As an administrator, I want to invite a person with a licence and a role, so that they can sign in with exactly the access they need.
- **US-002-02** As an administrator, I want to archive a person and later restore them, so that their history is kept when they leave and comes back if they return.
- **US-002-03** As an administrator, I want to give a guest an expiry date, so that a contractor's access ends on its own.
- **US-002-04** As an administrator, I want to build a permission set in steps (details, feature access, data access, review), so that I can see what it grants before saving.
- **US-002-05** As an administrator, I want to bundle permission sets into a role, so that I assign access by job function instead of per person.
- **US-002-06** As a limited administrator, I want the screens to stop me granting access I do not hold, so that access cannot grow beyond what my organisation gave me.
- **US-002-07** As an administrator, I want to preview and compare the effective access of people or permission sets, so that I can check access before and after a change.
- **US-002-08** As an administrator, I want to group checklists into departments and label records with tags, so that lists, permissions and analytics can be filtered by them, and new items join automatically.
- **US-002-09** As an administrator, I want to define custom fields and attach them, with checklists, to locations through associations, so that auditors answer the right questions before an audit starts.
- **US-002-10** As an administrator, I want to manage the location hierarchy, so that locations sit under regions and other levels used for scoping and analytics.

## Functional requirements

### All configuration lists

| ID | Requirement |
|---|---|
| FR-002-01 | Every list in this feature shall offer search, the filters named per screen below, server-side paging (10, 15, 25, 50 or 100 rows), a "Show archived" toggle and sortable columns, and shall sort alphabetically by name by default (demo developer notes). |
| FR-002-02 | Every create, update, archive, restore, assign and grant in this feature shall write the activity log with user, time, tenant and before and after values (constitution Article 5). |
| FR-002-03 | Every write shall be checked on the server against the caller's policies, licence tier and data scope (Article 3); the remote hides controls the caller cannot use, but that is never the only check. |
| FR-002-04 | Records are archived and restored, never deleted (Article 4). See Q2 for the demo's "permanently delete". |

### Users

| ID | Requirement |
|---|---|
| FR-002-05 | The Users list shall show user (name and email), status, licence, role, tags, reports to, last active and expiry, with a column chooser, and filters for user, licence, role, tags, reports to, status, expiry and access. |
| FR-002-06 | The system shall let an administrator invite one person with first name, last name, email, optional mobile number with country code, licence (Full, Lite or Guest), role, optional reports-to user, optional tags and optional licence expiry. There is no self sign-up. |
| FR-002-07 | Inviting a person shall create their sign-in account in the identity provider and send them an invitation; until first sign-in their status is Invited. |
| FR-002-08 | Only roles whose licence tier matches the chosen licence shall be offered, and the invite form shall preview the access the chosen role grants, per company. |
| FR-002-09 | The system shall let an administrator edit a user's name, mobile number, licence, role, reports to, tags, responsible locations and expiry, and see the user's activity log. |
| FR-002-10 | Archiving a user shall stop them signing in and keep every record they touched; restoring shall give their access back. An archived user does not use a licence seat. |
| FR-002-11 | When a user's licence expiry passes, the system shall stop them signing in and show them as expired, without an administrator acting. |
| FR-002-12 | The Owner's role and licence shall not be editable or archivable by anyone through the portal. Exactly one active Owner exists per tenant. Ownership transfer is a support task (Q9). |
| FR-002-13 | The Users page shall show, per licence tier, seats used and seats available, and refuse an invite, restore or licence change that would exceed the tier's seats (Q6). |
| FR-002-14 | The Users page shall show how many active users have no access defined (a role with no permission sets). |
| FR-002-15 | The system shall record each user's last sign-in time and show it as "Last active". |

### Roles

| ID | Requirement |
|---|---|
| FR-002-16 | The Roles list shall show role, licence, permission sets, users, created by, updated and status, with system roles grouped on top and expanded by default, and filters for role, licence, permission sets, users, created by and status. |
| FR-002-17 | The system shall let an administrator create and edit a role with a name, optional description and one or more permission sets, chosen from system and custom sets. |
| FR-002-18 | System roles (Owner, Admin, Auditor, Guest) and system permission sets shall not be editable or archivable. |
| FR-002-19 | A role's licence tier follows from its permission sets (Q4). If a change to a role's sets would change its tier, the system shall list the users who would lose the role and ask for confirmation before saving. |
| FR-002-20 | Archiving a role in use shall be refused until its users are moved to another role. |

### Permission sets

| ID | Requirement |
|---|---|
| FR-002-21 | The Permissions list shall show name, licence, access summary, scope summary, roles, users, updated and status, with system sets on top, and filters for name, licence, access, scope, data scope, roles, users and status. |
| FR-002-22 | Creating or editing a permission set shall go through four steps: Details (name, optional description, licence tier), Feature access, Data access, and Review and save, with a live summary on the Feature access and Data access steps. |
| FR-002-23 | Feature access shall list one row per module and menu item, with a level per row (for example off, read only, edit, full) and the extra capabilities recorded for that row (for example lock audit date, skip scheduled audits, reassign, reopen). Rows for modules not yet built show as coming soon and cannot be granted. The exact rows, levels and capabilities are a research item (R1). |
| FR-002-24 | The licence tier shall cap every row: the system shall refuse a level above what the tier allows (Full: everything; Lite: run audits and tasks, view and edit reports, tasks and checklists, no delete, export, configuration, user management or form builder; Guest: run audits and complete tasks, everything else view only or off). |
| FR-002-25 | Data access shall select companies (all or specific), locations (all, specific, by tag or by hierarchy node) and checklists (all, by department, by tag or specific). Selections by all, company, tag, department or hierarchy node are dynamic: records that later match are included without editing the set. |
| FR-002-26 | Each permission set is a self-contained capsule: its feature levels apply only to its own data selection. When several sets cover the same record, the most permissive level applies; selections from different sets are never combined into new combinations. |
| FR-002-27 | An administrator shall be able to grant only access they hold themselves: on every create, edit, role assignment and user licence or role change, the server shall refuse any feature level, capability, licence tier or data selection above the caller's own effective access for that data. The Owner is unrestricted. A dynamic selection is allowed only when everything it currently includes is inside the caller's data. |
| FR-002-28 | A permission set above the caller's ceiling shall open read-only above that ceiling, with a banner; the caller may lower those parts but not raise them. |

### Preview access

| ID | Requirement |
|---|---|
| FR-002-29 | The system shall show, read-only, the effective access of up to 5 users or 5 permission sets side by side, per company, masking anything outside the viewer's own access as "Outside your access". Nothing is saved. Export is covered by Q8. |

### Departments

| ID | Requirement |
|---|---|
| FR-002-30 | The Departments list shall show department, checklists, tags and status, with filters for department, checklists and tags. |
| FR-002-31 | The system shall let an administrator create and edit a department with a name (unique in the tenant), an icon (from a built-in set or an uploaded image), tags and checklists (Q1). |
| FR-002-32 | An archived department stays visible in history and analytics but cannot be given new checklists or tags, or chosen in new selections. |

### Tags

| ID | Requirement |
|---|---|
| FR-002-33 | The Tags page shall show tag categories as cards, each listing its tags with usage counts for locations, checklists and users; clicking a count shows where the tag is applied. |
| FR-002-34 | The system shall let an administrator add, rename and archive tag categories and tags. A tag belongs to exactly one category; tag names are unique within their category. |
| FR-002-35 | Tags can be applied to locations, checklists and users. An archived tag can no longer be applied, but records already tagged keep it and stay visible. |
| FR-002-36 | Renaming a tag or category shall change it everywhere it is shown, without changing which records carry it. |

### Custom fields

| ID | Requirement |
|---|---|
| FR-002-37 | The Custom fields list shall show field name, display name, type, association name, mandatory, in app and status, with filters for each. |
| FR-002-38 | The system shall let an administrator create and edit a custom field with a field name (unique in the tenant), optional display name, type (text, number, email, list with single choice, list with multiple choice, with its options), optional default value, mandatory, and show in app. |
| FR-002-39 | When the display name is blank, the field name is shown. Several fields may share a display name. Stored answers and associations stay linked to the field, so renaming never changes past data. |

### Associations

| ID | Requirement |
|---|---|
| FR-002-40 | The Associations list shall show name, company, locations, applies to, custom fields and status, with filters for each. |
| FR-002-41 | The system shall let an administrator create and edit an association with a scope (checklist and location, checklist and custom fields, or all), one or more checklists (individually, by department or by tag), a company (or all), locations, and custom fields. |
| FR-002-42 | An association needs at least one checklist and at least one location or custom field; one without a checklist is refused. Its name defaults from the chosen custom fields and may be edited; a duplicate name gets a number added. |
| FR-002-43 | Associations add to each other: several associations touching one checklist or location all apply. A checklist with no association is available wherever permissions allow. |

### Hierarchy

| ID | Requirement |
|---|---|
| FR-002-44 | The Location Hierarchy page shall let an administrator create hierarchy types (levels such as region and area) and nodes in a tree, and move or archive nodes; one hierarchy can be marked as the analytics spine. Locations are placed on a node (001). The People Hierarchy tab is covered by Q7. |

## Business rules

- **Licence tiers.** FULL, LITE, GUEST. The tier caps what any permission set built for it can grant (FR-002-24). A user's licence must match their role's tier.
- **Effective access.** A user's access is the set of capsules from their role's permission sets. A request is allowed when one capsule grants the action at a sufficient level for the target's company, location, department and checklist. This extends the 001 resolver (scopes combine as a union, empty means no restriction, plan A6) with per-capsule feature levels. The live Roles help text says "for data, they only see what every permission set allows", which conflicts with this; see Q3.
- **Grant ceiling.** Computed with the same resolver from the caller's own capsules, per company (FR-002-27). Owner is unrestricted.
- **Dynamic selections.** Selections by all, company, tag, department or hierarchy node are evaluated when access is checked, not copied when saved.
- **Archive, not delete.** Archived departments, tags, custom fields, associations, roles and permission sets stay in history and analytics and cannot be used in new selections. Archiving an archived record returns it unchanged and writes no log row (as in 001).
- **One Owner.** Exactly one active Owner per tenant, never editable through the portal.
- **Expiry.** Licence expiry is entered in the administrator's local time, stored in UTC, and takes effect at that instant.
- **Third-party assignees** are outside permissions (their rights are fixed by the actions feature, 006).

## Data

Fields traced to the recordings. Ids are 32-character lowercase hex; times UTC.

| Entity | Fields | Source |
|---|---|---|
| user (extends 001) | first name, last name, email, mobile number and country code, licence type, role, reports-to user, tags, responsible locations, licence expires at, status (Invited, Active, Expired, Archived), last active at, sign-in method | live `users/enriched` response (`name`, `email`, `phone`, `status`, `roleIds`, `roleNames`, `tags`, `hierarchyNodeId`, `licenseType`); demo Invite and Edit forms |
| role (extends 001) | name, description, licence type (derived, Q4), is system, permission set ids, created by, status | live `roles/enriched` response; demo Roles list |
| permission set (001 `policies`) | name, description, licence tier, is system, is default (Q5), feature levels and capabilities per row, data selections (companies, locations, checklists; static ids or dynamic by all, tag, department, hierarchy node), status | live New Permission screen and `policys/page`; 001 plan A19 payload shape |
| department | name, icon, tag ids, status; checklist membership (Q1) | live Add Department form, `departments/enriched`; demo Departments list |
| tag category | name, status | demo Add tag category; older admin portal adds description and "show in location, user" (Q10) |
| tag | category, name, status; usage counts by locations, checklists, users | demo Tags page |
| custom field | field name, display name, type, list options, default value, mandatory, show in app, status | demo Add custom field; older admin portal type list (text, number, email, list) |
| association | name, scope, company (or all), location selection, checklist selection (static or dynamic), custom field ids, is system (hidden, Q11), status | live New Association form; demo Associations list and developer notes |
| hierarchy type, node (001) | type, name, is analytics spine, status; node parent, name, code, path | live `hierarchytypes` response |
| tenant licence seats | seats per tier | demo Users page seat counts (Q6) |

Recorded values (names, emails, ids, sample roles) are not copied; only field names and behaviour.

## Outputs

- Preview access comparison (on screen; export per Q8).
- Activity log entries for every change in this feature, readable per user and per record.
- OpenAPI additions to `services/platform/openapi.json` for every new endpoint (Article 11).

## Acceptance criteria

- **AC-002-01** Given an administrator with user management, when they invite a person with a Lite licence and a Lite role, then the person appears as Invited, an account exists in the identity provider, an invitation is sent, and the activity log records the invite.
- **AC-002-02** Given the invite form with licence Guest chosen, when the role list opens, then only Guest roles are offered.
- **AC-002-03** Given an invited person, when they first sign in, then their status becomes Active and Last active shows that time.
- **AC-002-04** Given an active user, when an administrator archives them, then they can no longer sign in, their past records still show their name, and their seat is freed; when restored, their previous access returns.
- **AC-002-05** Given a guest whose licence expiry has passed, when they try to sign in or call any API, then they are refused and the list shows them as expired.
- **AC-002-06** Given the Owner, when any user tries to change the Owner's role or licence or archive them through the API, then the request is refused.
- **AC-002-07** Given the Full tier has no seats available, when an administrator invites a Full user, then the invite is refused with a message naming the tier.
- **AC-002-08** Given a role holding one Lite set, when an administrator adds a Full set, then before saving they see the list of users who would lose the role, and nothing changes if they cancel.
- **AC-002-09** Given a system role or system permission set, when anyone tries to edit or archive it through the API, then the request is refused.
- **AC-002-10** Given a Lite permission set, when the request asks for configuration access or delete on any row, then the server refuses it.
- **AC-002-11** Given a limited administrator whose access covers one company, when they save a permission set covering another company, or a feature level above their own, then the server refuses it and nothing is saved.
- **AC-002-12** Given a limited administrator, when they assign a role whose sets exceed their access to a user, then the server refuses it.
- **AC-002-13** Given a permission set scoped by a tag, when a new location gets that tag, then users holding the set can reach that location without the set being edited.
- **AC-002-14** Given a user with set A (edit departments, department 1) and set B (view departments, department 2), when they try to edit department 2, then the server refuses it, and editing department 1 succeeds.
- **AC-002-15** Given a viewer comparing two users in Preview access, when one user has access outside the viewer's own, then that part shows as "Outside your access" and nothing is saved.
- **AC-002-16** Given an archived department, when an administrator tries to add a checklist or tag to it, or choose it in a new permission set, then it is refused, and existing analytics still show it.
- **AC-002-17** Given a tag applied to three locations, when it is archived, then the three locations still show it, and it can no longer be applied to another location.
- **AC-002-18** Given a tag, when it is renamed, then every record that carried it shows the new name and the same records carry it.
- **AC-002-19** Given a new custom field whose field name already exists in the tenant, when it is saved, then it is refused with an error on the field name.
- **AC-002-20** Given a custom field with no display name, when it is shown to an auditor, then the field name is shown.
- **AC-002-21** Given a new association with locations and custom fields but no checklist, when it is saved, then it is refused.
- **AC-002-22** Given an association named like an existing one, when it is saved, then a number is added to its name.
- **AC-002-23** Given any list in this feature, when it opens, then it is sorted by name and offers search, filters, paging and an archived toggle.
- **AC-002-24** Given tenant A and tenant B, when a user of tenant A requests any department, tag, custom field, association, role, permission set or user of tenant B by id, then the result is "not found", for every new table (Article 2).
- **AC-002-25** Given any create, update, archive, restore, assign or grant in this feature, when it succeeds, then one activity log row records it with before and after values.
- **AC-002-26** Given a hierarchy with a node holding locations, when the node is archived, then the request is refused until its locations are moved.

## Out of scope

- Persona mode and testing personas (demo only).
- Drag to reorder columns and rows like a spreadsheet (demo developer note); the column chooser and sorting are in scope.
- Mobile number sign-in with a one-time code or PIN, and WhatsApp or SMS invitations (they need the notification channels feature). Email and password sign-in only.
- Custom invitation email templates (the "Invitation email" button), and bulk invite and custom field import from a file (Q12).
- Business units (an API was recorded but no screen).
- Buying licence seats ("Add licences"); billing is feature 009.
- Report tags from the older admin portal (reports feature, 006).
- Media gallery permissions (feature 009).
- Migrating existing tenants, users and data from the running system (a later feature).
- Enforcement of feature levels inside modules not yet built: each module enforces its own rows when it ships; this feature stores them and enforces configuration rows.

## Open questions

- **Q1** [NEEDS CLARIFICATION: Departments, associations, the checklist part of permission data access, and tag usage counts for checklists all need checklists, which the forms feature (003, form service) owns, and a service must not read another service's schema (Article 11). Recommendation: build everything else in 002, store checklist references as ids only, and deliver the checklist pickers, department membership and associations as a final task group after 003's checklist API exists. Until then, permission sets can select "all checklists" only.]
- **Q2** [NEEDS CLARIFICATION: The demo developer notes describe "permanently delete" for departments and tags, but constitution Article 4 says records are archived, not deleted. Recommendation: archive and restore only; any permanent delete needs a constitution amendment first.]
- **Q3** [NEEDS CLARIFICATION: The live Roles help says that with several permission sets "for data, they only see what every permission set allows" (an intersection), while the live and demo permission screens say each set applies to its own data and the most permissive level wins where sets overlap. Recommendation: follow the permission screens (per-set capsules, most permissive wins), as FR-002-26 says, which matches the 001 decision that scopes combine as a union.]
- **Q4** [NEEDS CLARIFICATION: How a role's licence tier is set. The demo says each user holds one role on the same licence, and that adding or removing permission sets can change a role's tier. Recommendation: a role's tier is the highest tier among its sets, and each user holds exactly one role whose tier equals their licence. 001 allows several roles per user; the data model keeps that table but the screens and API allow one.]
- **Q5** [NEEDS CLARIFICATION: The live Details step says "decide whether it's a default" for a permission set, but the control was not recorded. Recommendation: drop "default" from 002 unless you can describe what it should do.]
- **Q6** [NEEDS CLARIFICATION: Who sets the number of seats per licence tier before billing (009) exists. Recommendation: seats are stored per tenant and set by a support command; with no limit set, invites are not limited.]
- **Q7** [NEEDS CLARIFICATION: The People Hierarchy tab was recorded empty, with the text "Define your organizational structure and user roles". Recommendation: in 002 the people hierarchy is the reports-to chain on users, shown read-only as a tree; a separate people hierarchy editor waits until analytics (007) shows a need.]
- **Q8** [NEEDS CLARIFICATION: Preview access has "Export to Excel". Recommendation: export as CSV, which opens in Excel and needs no new package; a true .xlsx export needs a package named in the plan.]
- **Q9** [NEEDS CLARIFICATION: Ownership transfer is "back-end only, done by support". Recommendation: a support command in the platform service (like the seed command), logged in the activity log; no screen.]
- **Q10** [NEEDS CLARIFICATION: The older admin portal gave a tag category a description and "show in location, user" switches; the live and demo portals show a name only. Recommendation: name only, as in the current portals.]
- **Q11** [NEEDS CLARIFICATION: The demo notes say each permission set owns a hidden system association linking its companies, locations and checklists. Recommendation: treat this as the demo's way of keeping sets apart; 002 achieves the same with permission set capsules (FR-002-26) and creates no hidden associations, unless research finds a behaviour that needs them.]
- **Q12** [NEEDS CLARIFICATION: Bulk invite and custom field import from a file appear in the demo. Recommendation: out of scope for 002, as listed above; add them to a later feature with a file format agreed first.]
- **Q13** [NEEDS CLARIFICATION: The live associations help says an association can be "flexible or locked", but no control for this was recorded. Recommendation: leave out of 002 until the behaviour is described.]
