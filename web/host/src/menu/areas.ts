import type { BreadcrumbItem, MenuArea, MenuPage, SidebarItem } from "@getaudits/ui-kit";
import { ACCOUNT_PAGE } from "./menu";

/** A page id as `buildMenu` names it, and the name the menu shows. */
type Entry = [id: string, label: string];
type AreaPlan = { id: string; label: string; icon: string; sections: { heading?: string; pages: Entry[] }[] };

/**
 * The six areas (023 FR-023-01): what people come to do, not which module serves it. The host
 * owns the order because one area mixes pages of several modules (plan A1). A seventh, Staff, only
 * ever shows to GetAudits' own people (027 FR-027-05).
 */
export const AREAS: AreaPlan[] = [
  {
    id: "today",
    label: "Today",
    icon: "today",
    sections: [
      {
        pages: [
          ["analytics/brief", "Brief"],
          ["actions/mine", "My actions"],
          ["notifications/", "My notifications"],
          ["copilot/", "Copilot"],
        ],
      },
      { heading: "You", pages: [["notifications/preferences", "My preferences"], ["account", "My account"], ["support/", "Help"]] },
    ],
  },
  {
    id: "audits",
    label: "Audits",
    icon: "clipboard",
    sections: [
      {
        pages: [
          ["audits", "All audits"],
          ["schedules", "Schedules"],
          ["workflows/approvals", "Pending approvals"],
          ["configuration/group-audits", "Group audits"],
          ["media/", "Media gallery"],
        ],
      },
      {
        heading: "Output",
        pages: [["reports/", "Summary reports"], ["media/reports", "Media reports"], ["reports/settings", "Report settings"]],
      },
    ],
  },
  {
    id: "actions",
    label: "Actions",
    icon: "flag",
    sections: [
      { pages: [["actions/", "All actions"], ["actions/extensions", "Extension requests"], ["actions/schedules", "Action schedules"]] },
      { heading: "Rules", pages: [["actions/assignees", "Assignee rules"], ["actions/settings", "Action settings"]] },
    ],
  },
  {
    id: "checklists",
    label: "Checklists",
    icon: "list",
    sections: [
      {
        pages: [
          ["forms/get-started", "Get started"],
          ["forms/", "Checklist builder"],
          ["forms/checklists", "Checklists"],
          ["forms/templates", "Template library"],
        ],
      },
      { heading: "Help", pages: [["forms/get-started/learn", "Guides"], ["forms/get-started/requests", "My requests"]] },
      { heading: "Rules", pages: [["workflows/", "Approval workflows"]] },
    ],
  },
  {
    id: "insights",
    label: "Insights",
    icon: "chart",
    sections: [
      {
        pages: [
          ["analytics/performance", "Performance"],
          ["analytics/", "Home"],
          ["analytics/dashboard", "Dashboard"],
          ["analytics/summary", "Summary"],
          ["analytics/trends", "Trends"],
          ["analytics/performance/auditors", "Performance analysis"],
          ["analytics/management", "Management view"],
        ],
      },
      {
        heading: "Follow-up",
        pages: [["analytics/actions", "Action plan"], ["analytics/incidents", "Incidents"], ["analytics/incidents/summary", "Incident summary"]],
      },
      {
        heading: "Explore",
        pages: [
          ["analytics/insights", "Insights by module"],
          ["analytics/search", "Smart search"],
          ["analytics/search/answers", "Dynamic search"],
          ["analytics/export", "Export"],
          ["analytics/settings", "Analytics settings"],
        ],
      },
    ],
  },
  {
    id: "setup",
    label: "Setup",
    icon: "settings",
    sections: [
      {
        heading: "Places",
        pages: [
          ["configuration/locations", "Locations"],
          ["configuration/companies", "Companies"],
          ["configuration/hierarchy", "Location hierarchy"],
          ["configuration/departments", "Departments"],
        ],
      },
      {
        heading: "People",
        pages: [
          ["configuration/users", "Users"],
          ["joining/invitations", "Invitations"],
          ["configuration/roles", "Roles"],
          ["configuration/permissions", "Permission sets"],
          ["configuration/people-seen", "People seen"],
          ["joining/settings", "Invitation settings"],
        ],
      },
      {
        heading: "Data",
        pages: [
          ["configuration/custom-fields", "Custom fields"],
          ["configuration/associations", "Associations"],
          ["configuration/tags", "Tags"],
        ],
      },
      {
        heading: "Messages",
        pages: [
          ["notifications/system", "System notifications"],
          ["notifications/custom", "Custom notifications"],
          ["notifications/templates", "Email templates"],
          ["notifications/rules", "Distribution rules"],
          ["notifications/channels", "Channels"],
          ["notifications/broadcasts", "Broadcasts"],
          ["notifications/deliveries", "Delivery log"],
        ],
      },
      {
        heading: "Account",
        pages: [
          ["configuration/governance", "Governance"],
          ["configuration/sessions", "Who is signed in"],
          ["configuration/past-changes", "Past changes"],
          ["configuration/audit-trail", "Audit trail"],
          ["analytics/configuration-health", "Configuration health"],
          ["configuration/billing", "Billing"],
          ["copilot/settings", "AI settings"],
          ["configuration/api-keys", "API keys"],
          ["configuration/api-reference", "API reference"],
          ["notifications/webhooks", "Webhooks"],
        ],
      },
    ],
  },
  {
    id: "staff",
    label: "Staff",
    icon: "users",
    sections: [
      { pages: [["support/overview", "Overview"], ["support/customers", "Customers"], ["joining/staff", "Invitations"], ["support/announcements", "Announcements"]] },
      { heading: "Support", pages: [["support/inbox", "Inbox"], ["support/people", "Find a person"]] },
      { heading: "Our team", pages: [["support/team", "Team"], ["support/log", "Staff log"]] },
    ],
  },
];

/** Where a page no area names goes, by its module's menu group (plan A2). */
const FALLBACK: Record<string, string> = { operate: "audits", setup: "setup", insights: "insights" };

/**
 * The areas the user may open, from the modules and pages `buildMenu` already filtered. A page
 * no area names joins the end of the area its group points to, so none is lost (BR-023-02).
 */
export function buildAreas(items: SidebarItem[]): MenuArea[] {
  const open = new Map<string, MenuPage>([[ACCOUNT_PAGE.id, ACCOUNT_PAGE]]);
  const left = new Map<string, string>();
  for (const item of items) {
    const pages = item.children?.length ? item.children : [item];
    for (const { id, label, href } of pages) {
      open.set(id, { id, label, href });
      left.set(id, FALLBACK[item.group ?? ""] ?? "setup");
    }
  }
  // A person with no module at all gets the "nothing available" page, not a menu of one.
  if (items.length === 0) return [];
  const areas = AREAS.map((plan) => ({
    plan,
    sections: plan.sections.map(({ heading, pages }) => ({
      ...(heading ? { heading } : {}),
      pages: pages.flatMap(([id, label]) => {
        const page = open.get(id);
        left.delete(id);
        return page ? [{ ...page, label }] : [];
      }),
    })),
  }));
  return areas.flatMap(({ plan, sections }) => {
    const rest = [...left].filter(([, area]) => area === plan.id).map(([id]) => open.get(id)!);
    const shown = [...sections, { ...(sections.some((s) => s.pages.length) ? { heading: "More" } : {}), pages: rest }].filter(
      (s) => s.pages.length,
    );
    const first = shown[0]?.pages[0];
    return first ? [{ id: plan.id, label: plan.label, icon: plan.icon, href: first.href, sections: shown }] : [];
  });
}

/** Every page of an area, in menu order. */
export const pagesOf = (area: MenuArea): MenuPage[] => area.sections.flatMap((s) => s.pages);

/**
 * The area of the current page. A module address that matches no listed page takes the area
 * holding most of that module's pages.
 */
export function areaOf(areas: MenuArea[], activeId: string | undefined): MenuArea | undefined {
  if (!activeId) return undefined;
  const exact = areas.find((a) => pagesOf(a).some((p) => p.id === activeId));
  if (exact) return exact;
  const count = (a: MenuArea) => pagesOf(a).filter((p) => p.id.startsWith(`${activeId}/`)).length;
  const most = [...areas].sort((a, b) => count(b) - count(a))[0];
  return most && count(most) ? most : undefined;
}

/** The breadcrumb for the current page (023 FR-023-05): the area, then the page. */
export function breadcrumbFor(areas: MenuArea[], activeId: string | undefined, pathname = ""): BreadcrumbItem[] {
  const area = areaOf(areas, activeId);
  if (!area) return [];
  const page = pagesOf(area).find((p) => p.id === activeId);
  if (!page) return [{ label: area.label }];
  // Below a listed page (one checklist, one audit) its name leads back to it.
  const below = pathname.startsWith(`${page.href}/`) && pathname !== `${page.href}/`;
  return [{ label: area.label, href: area.href }, { label: page.label, ...(below ? { href: page.href } : {}) }];
}
