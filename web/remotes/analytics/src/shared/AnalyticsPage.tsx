import { PageHeader, type PageAction } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router";
import { FilterPanel } from "../filters/FilterPanel";

const FILTER_KEYS = ["from", "to", "company", "checklist", "location", "locationTag", "field", "failedOnly"];

/** Session storage key for the last analytics filters (017 plan A8). */
export const FILTERS_KEY = "getaudits.analytics.filters";

/** Only the filter parameters, so another page starts with its own settings. */
export function filterSearch(search: string): string {
  const all = new URLSearchParams(search);
  const out = new URLSearchParams();
  for (const key of FILTER_KEYS) for (const value of all.getAll(key)) out.append(key, value);
  return out.toString();
}

/**
 * Keeps the analytics filters between pages now that the side menu, not a page bar, moves
 * between them (017 FR-017-09): filters in the address are remembered for the session, and a
 * page opened without any gets the last ones back, still in the address (FR-007-02). Filters
 * cleared while the page is open are forgotten, so Clear all stays cleared (023).
 */
export function useKeptFilters(): void {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const opened = useRef<string | null>(null);
  useEffect(() => {
    const kept = filterSearch(search);
    const cleared = !kept && opened.current === pathname;
    opened.current = pathname;
    let saved: string | null = null;
    try {
      if (kept) sessionStorage.setItem(FILTERS_KEY, kept);
      else if (cleared) sessionStorage.removeItem(FILTERS_KEY);
      else saved = sessionStorage.getItem(FILTERS_KEY);
    } catch {
      return; // storage blocked: pages still work with their default filters
    }
    if (!kept && saved) {
      const rest = new URLSearchParams(search);
      for (const [key, value] of new URLSearchParams(saved)) rest.append(key, value);
      navigate({ pathname, search: `?${rest.toString()}` }, { replace: true });
    }
  }, [pathname, search, navigate]);
}

/** Header and the one filter bar shared by every analytics page (FR-007-01). */
export function AnalyticsPage({
  title,
  description,
  actions,
  more,
  children,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  /** Less used actions, such as Export, in the header's More menu (018 FR-018-11). */
  more?: PageAction[];
  children: ReactNode;
}) {
  useKeptFilters();
  return (
    <div className="an-page">
      <PageHeader title={title} description={description} actions={actions} more={more} />
      <FilterPanel />
      {children}
    </div>
  );
}
