import { useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useState } from "react";
import { Link } from "react-router";
import { copilotFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { InsightsIn, InsightsOut } from "../api/generated/copilot/types.gen";
import { useFilters } from "../filters/useFilters";
import { useResource } from "../shared/useResource";

/** Feature and action for Copilot (010 T1); the AI insights tab needs it and AI on. */
export const COPILOT = { feature: "feat:copilot", use: "copilot:portal:view" } as const;
const UNUSED_FILTERS = ["locationTag", "personSeen", "field", "failedOnly"];
const ANALYTICS_PREFIX = "/analytics/";

/** The copilot service links to analytics pages by their path; this remote may sit elsewhere. */
export function pageOf(root: string, link: string): string {
  return link.startsWith(ANALYTICS_PREFIX) ? `${root}${link.slice(ANALYTICS_PREFIX.length)}` : link;
}

const left = (n: number) => `${n} ${n === 1 ? "refresh" : "refreshes"} left today for your organisation`;

/**
 * AI insights tab on the management view (010 T12; FR-010-15): three to five observations for the
 * page's period and filters, each with its figures and a link to them. Today's insights for the
 * same filters are kept by the copilot service, so opening the tab again costs nothing; Refresh
 * asks again (a few times a day per organisation, plan A14).
 */
export function AiInsights({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { filters, search } = useFilters();
  const body: InsightsIn = {
    from: filters.from,
    to: filters.to,
    companyIds: filters.company,
    locationIds: filters.location,
    checklistIds: filters.checklist,
  };
  const key = JSON.stringify(body);
  const result = useResource(
    (signal) => copilotFetch<InsightsOut>(apiClient, "/insights", { method: "POST", body: { ...body, refresh: false }, signal }),
    key,
  );
  const [fresh, setFresh] = useState<{ key: string; data: InsightsOut } | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [problem, setProblem] = useState<{ key: string; message: string } | null>(null);
  const data = fresh?.key === key ? fresh.data : result.data;

  async function refresh() {
    setRefreshing(true);
    setProblem(null);
    try {
      const next = await copilotFetch<InsightsOut>(apiClient, "/insights", { method: "POST", body: { ...body, refresh: true } });
      setFresh({ key, data: next });
    } catch (error) {
      setProblem({ key, message: error instanceof ApiFailure ? error.problem.message : "Something went wrong. Try again." });
    } finally {
      setRefreshing(false);
    }
  }

  if (result.status === "error" && !data) return <ErrorPanel title="AI insights could not be written" message={result.message} onRetry={result.reload} />;
  if (!data || (result.status === "loading" && fresh?.key !== key)) return <Spinner label="Writing AI insights" />;
  const params = new URLSearchParams(search);
  const partial = UNUSED_FILTERS.some((k) => params.has(k));
  const insight = data.insight;
  return (
    <div className="an-ai">
      {partial ? <p className="an-notice">AI insights use the dates, companies, locations and checklists you chose. Other filters are not applied to them.</p> : null}
      {insight ? (
        <>
          <p className="an-ai__label" role="note">
            {insight.label}
          </p>
          <ol className="an-ai__list" aria-label="AI insights">
            {insight.observations.map((o, i) => (
              <li key={i} className="an-ai__item">
                <p className="an-ai__text">{o.text}</p>
                <p className="an-ai__figures">{o.figures}</p>
                <Link to={pageOf(root, o.link)}>{`See the figures: ${o.label}`}</Link>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <EmptyState title="No AI insights for these filters" description={data.note ?? "Change the filters or try again later."} />
      )}
      {insight ? (
        <div className="an-ai__actions">
          <Button variant="secondary" onClick={refresh} loading={refreshing} disabled={data.refreshesLeft <= 0}>
            Refresh
          </Button>
          <span className="an-ai__left">{left(Math.max(0, data.refreshesLeft))}</span>
        </div>
      ) : null}
      {problem?.key === key ? (
        <p className="an-notice" role="alert">
          {problem.message}
        </p>
      ) : null}
    </div>
  );
}
