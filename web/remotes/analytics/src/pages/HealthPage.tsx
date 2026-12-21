import { useCan, useHost } from "@getaudits/host-contract";
import { Button, DateTimeText, EmptyState, ErrorPanel, PageHeader, Spinner, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { CheckResult, HealthOut } from "../api/generated/analytics/types.gen";
import { ANALYTICS } from "../features";
import { AnalyticsNav } from "../shared/AnalyticsPage";
import { useResource } from "../shared/useResource";

/** Each status in words; colour only repeats what the words say. */
export const STATUS_TEXT: Record<string, string> = {
  ok: "No gaps",
  attention: "Needs attention",
  unavailable: "Could not run",
  not_run: "Not run yet",
};

function Check({ check }: { check: CheckResult }) {
  const more = check.found - check.items.length;
  return (
    <li className="an-health__check" data-status={check.status}>
      <h2 className="an-subhead">{check.title}</h2>
      <p>
        <strong>{STATUS_TEXT[check.status] ?? check.status}</strong>
        {check.status === "attention" ? ` (${check.found} found)` : null}
        {check.message ? ` ${check.message}` : null}
      </p>
      {check.items.length ? (
        <ul className="an-health__gaps" aria-label={`${check.title}: gaps`}>
          {check.items.map((gap) => (
            <li key={gap.id}>
              {gap.name} <Link to={gap.fixPath} aria-label={`Fix ${gap.name}`}>Fix</Link>
            </li>
          ))}
        </ul>
      ) : null}
      {more > 0 ? <p className="an-muted">{`and ${more} more not listed here.`}</p> : null}
    </li>
  );
}

/** Configuration health: gaps that stop audits, actions or schedules working, each with a link to fix it (FR-009-17). */
export function HealthPage({ root }: { root: string }) {
  const { apiClient } = useHost();
  const toast = useToast();
  const full = useCan(ANALYTICS.full);
  const result = useResource((signal) => analyticsFetch<HealthOut>(apiClient, "/configuration-health", { signal }), "health");
  const [running, setRunning] = useState(false);
  const [fresh, setFresh] = useState<HealthOut | null>(null);
  const d = fresh ?? result.data;

  async function run() {
    setRunning(true);
    try {
      setFresh(await analyticsFetch<HealthOut>(apiClient, "/configuration-health/run", { method: "POST" }));
      toast.show({ tone: "success", message: "The checks ran. The results are below." });
    } catch (error) {
      toast.show({ tone: "error", message: error instanceof ApiFailure ? error.problem.message : "The checks could not run." });
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="an-page">
      <PageHeader
        title="Configuration health"
        description="Gaps in set up that stop audits, actions or schedules from working, each with a link to fix it."
        actions={
          full ? (
            <Button variant="primary" onClick={run} loading={running}>
              Re-run check
            </Button>
          ) : undefined
        }
      />
      <AnalyticsNav root={root} />
      {!full ? (
        <EmptyState title="Only Full licences can see configuration health" description="Ask an administrator for access." />
      ) : result.status === "error" && !d ? (
        <ErrorPanel title="Configuration health could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading configuration health" />
      ) : (
        <>
          <p className="an-muted" aria-live="polite">
            {d.ranAt ? (
              <>
                Last run <DateTimeText value={d.ranAt} timeZone="UTC" />
                {d.checks.find((c) => c.ranBy)?.ranBy ? ` by ${d.checks.find((c) => c.ranBy)?.ranBy}` : ""}.
              </>
            ) : (
              "The checks have not run yet. Select Re-run check to run them now."
            )}
          </p>
          <ul className="an-health" aria-label="Checks">
            {d.checks.map((c) => (
              <Check key={c.key} check={c} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
