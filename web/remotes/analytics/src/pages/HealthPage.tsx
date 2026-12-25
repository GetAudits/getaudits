import { useCan, useHost } from "@getaudits/host-contract";
import {
  Button,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  PageHeader,
  Spinner,
  Status,
  useToast,
  type Column,
  type StatusTone,
} from "@getaudits/ui-kit";
import { useState } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { CheckResult, HealthOut } from "../api/generated/analytics/types.gen";
import { ANALYTICS } from "../features";
import { useResource } from "../shared/useResource";

/** Each status in words; colour only repeats what the words say. */
export const STATUS_TEXT: Record<string, string> = {
  ok: "No gaps",
  attention: "Needs attention",
  unavailable: "Could not run",
  not_run: "Not run yet",
};

const STATUS_TONE: Record<string, StatusTone> = { ok: "ok", attention: "bad", unavailable: "wait" };

function Gaps({ check }: { check: CheckResult }) {
  const more = check.found - check.items.length;
  return (
    <>
      {check.message ? <p>{check.message}</p> : null}
      {check.status === "attention" ? <p>{`${check.found} found`}</p> : null}
      {check.items.length ? (
        <ul className="an-health__gaps" aria-label={`${check.title}: gaps`}>
          {check.items.map((gap) => (
            <li key={gap.id}>
              {gap.name}{" "}
              <Link to={gap.fixPath} aria-label={`Fix ${gap.name}`}>
                Fix
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {more > 0 ? <p className="an-muted">{`and ${more} more not listed here.`}</p> : null}
    </>
  );
}

const COLUMNS: Column<CheckResult>[] = [
  { key: "title", header: "Check" },
  { key: "found", header: "What we found", render: (c) => <Gaps check={c} /> },
  { key: "status", header: "Status", render: (c) => <Status tone={STATUS_TONE[c.status]}>{STATUS_TEXT[c.status] ?? c.status}</Status> },
];

/** Configuration health: gaps that stop audits, actions or schedules working, each with a link to fix it (FR-009-17). */
export function HealthPage() {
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
        description="Gaps that would stop audits, actions or schedules from working."
        actions={
          full ? (
            <Button variant="primary" onClick={run} loading={running}>
              Re-run check
            </Button>
          ) : undefined
        }
      />
      {!full ? (
        <EmptyState title="Only Full licences can see configuration health" description="Ask an administrator for access." />
      ) : result.status === "error" && !d ? (
        <ErrorPanel title="Configuration health could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading configuration health" />
      ) : (
        <>
          {d.ranAt ? (
            <p className="an-health__figure">
              <strong>{`${d.checks.filter((c) => c.status === "ok").length} of ${d.checks.length}`}</strong> checks passed
            </p>
          ) : null}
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
          <DataTable
            views={false}
            caption="Checks"
            columns={COLUMNS}
            rows={d.checks}
            getRowId={(c) => c.key}
            page={1}
            size={Math.max(d.checks.length, 1)}
            total={d.checks.length}
            onChange={() => undefined}
          />
        </>
      )}
    </div>
  );
}
