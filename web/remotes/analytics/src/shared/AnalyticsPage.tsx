import { PageHeader } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import { useCan } from "@getaudits/host-contract";
import { Link, useLocation } from "react-router";
import { ANALYTICS } from "../features";
import { FilterPanel } from "../filters/FilterPanel";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";

/** The analytics pages, in menu order; each link keeps the filters (FR-007-02). */
export const PAGES: { path: string; label: string; need?: "full" }[] = [
  { path: "", label: "Home" },
  { path: "dashboard", label: "Dashboard" },
  { path: "summary", label: "Summary" },
  { path: "trends", label: "Trends" },
  { path: "performance", label: "Performance" },
  { path: "performance/auditors", label: "Performance analysis" },
  { path: "actions", label: "Action plan" },
  { path: "incidents", label: "Incidents" },
  { path: "incidents/summary", label: "Incident summary" },
  { path: "insights/audits", label: "Insights" },
  { path: "search", label: "Smart search" },
  { path: "search/answers", label: "Dynamic search" },
  { path: "export", label: "Export" },
  { path: "management", label: "Management view", need: "full" },
  { path: "configuration-health", label: "Configuration health", need: "full" },
  { path: "settings", label: "Settings", need: "full" },
];

const FILTER_KEYS = ["from", "to", "company", "checklist", "location", "locationTag", "field", "failedOnly"];

/** Only the filter parameters, so another page starts with its own settings. */
function filterSearch(search: string): string {
  const all = new URLSearchParams(search);
  const out = new URLSearchParams();
  for (const key of FILTER_KEYS) for (const value of all.getAll(key)) out.append(key, value);
  return out.toString();
}

export function AnalyticsNav({ root }: { root: string }) {
  const { pathname } = useLocation();
  const { search } = useFilters();
  const here = pathname.startsWith(root) ? pathname.slice(root.length).replace(/\/$/, "") : "";
  const kept = filterSearch(search);
  const full = useCan(ANALYTICS.full);
  // Insights has four sub pages and the management view a drill down; their menu entry stays marked.
  const current = here.startsWith("insights/") ? "insights/audits" : here.startsWith("management/") ? "management" : here;
  return (
    <nav aria-label="Analytics pages" className="an-nav">
      <ul>
        {PAGES.filter((p) => p.need !== "full" || full).map((p) => (
          <li key={p.path}>
            <Link to={pageLink(root, p.path, kept)} aria-current={current === p.path ? "page" : undefined}>
              {p.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Header, page links and the one filter bar shared by every analytics page (FR-007-01). */
export function AnalyticsPage({
  root,
  title,
  description,
  actions,
  children,
}: {
  root: string;
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="an-page">
      <PageHeader title={title} description={description} actions={actions} />
      <AnalyticsNav root={root} />
      <FilterPanel />
      {children}
    </div>
  );
}
