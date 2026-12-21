/**
 * Feature keys and actions this remote uses, as granted by the platform service
 * (services/platform/src/getaudits_platform/entitlements.py). The server checks them again.
 */
export const REQUIRED_FEATURES: Record<string, string[]> = {
  "feat:companies": ["company:portal:view", "company:portal:create", "company:portal:edit", "company:portal:archive"],
  "feat:locations": [
    "location:portal:view",
    "location:portal:create",
    "location:portal:edit",
    "location:portal:archive",
  ],
  "feat:users": ["user:portal:view", "user:portal:create", "user:portal:edit", "user:portal:archive"],
  "feat:roles": ["role:portal:view", "role:portal:create", "role:portal:edit", "role:portal:archive"],
  "feat:policies": ["policy:portal:view", "policy:portal:create", "policy:portal:edit", "policy:portal:archive"],
  "feat:tags": ["tag:portal:view", "tag:portal:create", "tag:portal:edit", "tag:portal:archive"],
  "feat:custom_fields": [
    "custom_field:portal:view",
    "custom_field:portal:create",
    "custom_field:portal:edit",
    "custom_field:portal:archive",
  ],
  "feat:hierarchy_nodes": [
    "hierarchy_node:portal:view",
    "hierarchy_node:portal:create",
    "hierarchy_node:portal:edit",
    "hierarchy_node:portal:archive",
  ],
  "feat:associations": [
    "association:portal:view",
    "association:portal:create",
    "association:portal:edit",
    "association:portal:archive",
  ],
  "feat:departments": [
    "department:portal:view",
    "department:portal:create",
    "department:portal:edit",
    "department:portal:archive",
  ],
  /** Public API keys (feature 011): view lists, create makes, edit rotates, archive revokes. */
  "feat:api_keys": ["api_key:portal:view", "api_key:portal:create", "api_key:portal:edit", "api_key:portal:archive"],
  /** 009 T17: governance settings and the audit trail (Full users with configuration access). */
  "feat:governance": ["governance:portal:view", "governance:portal:create", "governance:portal:edit", "governance:portal:archive"],
  "feat:audit_trail": ["audit_trail:portal:view", "audit_trail:portal:create", "audit_trail:portal:edit", "audit_trail:portal:archive"],
  /** 009 T22: people seen and group audits, kept by the audits service. */
  "feat:people_seen": ["person_seen:portal:view", "person_seen:portal:create", "person_seen:portal:edit", "person_seen:portal:archive"],
  "feat:group_audits": ["group_audit:portal:view", "group_audit:portal:create", "group_audit:portal:edit", "group_audit:portal:archive"],
};

export const ACTIONS = {
  personSeen: {
    view: "person_seen:portal:view",
    create: "person_seen:portal:create",
    edit: "person_seen:portal:edit",
    archive: "person_seen:portal:archive",
  },
  groupAudit: {
    view: "group_audit:portal:view",
    create: "group_audit:portal:create",
    edit: "group_audit:portal:edit",
    archive: "group_audit:portal:archive",
  },
  auditTrail: { view: "audit_trail:portal:view" },
  governance: { view: "governance:portal:view", edit: "governance:portal:edit" },
  apiKey: {
    view: "api_key:portal:view",
    create: "api_key:portal:create",
    edit: "api_key:portal:edit",
    archive: "api_key:portal:archive",
  },
  association: {
    view: "association:portal:view",
    create: "association:portal:create",
    edit: "association:portal:edit",
    archive: "association:portal:archive",
  },
  /** Checklists belong to the forms module; this module reads them for selections (plan A18). */
  checklist: { view: "checklist:portal:view", edit: "checklist:portal:edit" },
  company: {
    view: "company:portal:view",
    create: "company:portal:create",
    edit: "company:portal:edit",
    archive: "company:portal:archive",
  },
  location: {
    view: "location:portal:view",
    create: "location:portal:create",
    edit: "location:portal:edit",
    archive: "location:portal:archive",
  },
  user: {
    view: "user:portal:view",
    create: "user:portal:create",
    edit: "user:portal:edit",
    archive: "user:portal:archive",
  },
  role: {
    view: "role:portal:view",
    create: "role:portal:create",
    edit: "role:portal:edit",
    archive: "role:portal:archive",
  },
  policy: {
    view: "policy:portal:view",
    create: "policy:portal:create",
    edit: "policy:portal:edit",
    archive: "policy:portal:archive",
  },
  customField: {
    view: "custom_field:portal:view",
    create: "custom_field:portal:create",
    edit: "custom_field:portal:edit",
    archive: "custom_field:portal:archive",
  },
  hierarchy: {
    view: "hierarchy_node:portal:view",
    create: "hierarchy_node:portal:create",
    edit: "hierarchy_node:portal:edit",
    archive: "hierarchy_node:portal:archive",
  },
  department: {
    view: "department:portal:view",
    create: "department:portal:create",
    edit: "department:portal:edit",
    archive: "department:portal:archive",
  },
  tag: {
    view: "tag:portal:view",
    create: "tag:portal:create",
    edit: "tag:portal:edit",
    archive: "tag:portal:archive",
  },
} as const;
