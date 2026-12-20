import { PageHeader } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { FilterPanel } from "../filters/FilterPanel";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";

/** The analytics pages, in menu order; each link keeps the filters (FR-007-02). */
export const PAGES: { path: string; label: string }[] = [
  { path: "", label: "Home" },
  { path: "dashboard", label: "Dashboard" },
  { path: "summary", label: "Summary" },
  { path: "trends", label: "Trends" },
  { path: "performance", label: "Performance" },
  { path: "performance/auditors", label: "Performance analysis" },
  { path: "actions", label: "Action plan" },
  { path: "incidents", label: "Incidents" },
  { path: "incidents/summary", label: "Incident summary" },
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
  return (
    <nav aria-label="Analytics pages" className="an-nav">
      <ul>
        {PAGES.map((p) => (
          <li key={p.path}>
            <Link to={pageLink(root, p.path, kept)} aria-current={here === p.path ? "page" : undefined}>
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
