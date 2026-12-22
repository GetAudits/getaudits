import { useCan, useHost } from "@getaudits/host-contract";
import { AiInsights, COPILOT } from "./AiInsights";
import { EmptyState, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { Link, useParams } from "react-router";
import { analyticsFetch } from "../api/client";
import type {
  BenchmarkingOut,
  ContractsOut,
  Differences,
  Figures,
  ManagerLocationsOut,
  ManagersOut,
} from "../api/generated/analytics/types.gen";
import { ANALYTICS } from "../features";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { num, pct } from "../shared/format";
import { useChoiceParam } from "../shared/pageParams";
import { Tabs } from "@getaudits/ui-kit";
import { useResource } from "../shared/useResource";

export const MANAGEMENT_TABS = ["managers", "contracts", "benchmarking", "ai"] as const;
type Tab = (typeof MANAGEMENT_TABS)[number];
const TAB_LABELS: Record<Tab, string> = { managers: "Management", contracts: "Contracts", benchmarking: "Benchmarking", ai: "AI insights" };
const NO_ACTIONS = "Action figures need access to Actions.";

/** A difference in points, with its sign in words as well as the number. */
export function difference(v: number | null | undefined): string {
  if (v === null || v === undefined) return "No data";
  if (v === 0) return "Same";
  return `${v > 0 ? "+" : ""}${v} (${v > 0 ? "above" : "below"})`;
}

const days = (v: number | null | undefined) =>
  v === null || v === undefined ? "No data" : `${v} ${v === 1 ? "day" : "days"}`;
const NO_ON_TIME = "Closed on time figures need closed actions and access to Actions.";

function FullOnly({ root, title, children }: { root: string; title: string; children: React.ReactNode }) {
  const full = useCan(ANALYTICS.full);
  return (
    <AnalyticsPage root={root} title={title} description="Team, contractor and location figures for the chosen filters. Figures describe results; they are not a compliance rating.">
      {full ? children : <EmptyState title="Only Full licences can see the management view" description="Ask an administrator for access." />}
    </AnalyticsPage>
  );
}

/**
 * Management view: managers, contracts and benchmarking tabs (FR-009-14 to 16), and AI insights
 * while AI is on and the person may use Copilot (010 T12; FR-010-02, 15).
 */
export function ManagementPage({ root }: { root: string }) {
  const { entitlement } = useHost();
  const canCopilot = useCan(COPILOT.use);
  const ai = entitlement.flags.ai === true && canCopilot;
  const tabs = ai ? MANAGEMENT_TABS : MANAGEMENT_TABS.filter((t) => t !== "ai");
  const [tab, setTab] = useChoiceParam<Tab>("tab", tabs, "managers");
  return (
    <FullOnly root={root} title="Management view">
      <Tabs label="Management view" idPrefix="mv" tabs={tabs.map((key) => ({ key, label: TAB_LABELS[key] }))} value={tab} onChange={setTab} />
      <div id="mv-panel" role="tabpanel" aria-labelledby={`mv-tab-${tab}`} className="an-tabpanel">
        {tab === "managers" ? <Managers root={root} /> : tab === "contracts" ? <Contracts /> : tab === "ai" ? <AiInsights root={root} /> : <Benchmarking />}
      </div>
    </FullOnly>
  );
}

function Managers({ root }: { root: string }) {
  const { apiClient } = useHost();
  const { query, search } = useFilters();
  const q = query({});
  const result = useResource((signal) => analyticsFetch<ManagersOut>(apiClient, "/management/managers", { query: q, signal }), q);
  const d = result.data;
  if (result.status === "error" && !d) return <ErrorPanel title="Managers could not be loaded" message={result.message} onRetry={result.reload} />;
  if (!d) return <Spinner label="Loading managers" />;
  if (!d.items.length) return <EmptyState title="No managers yet" description="A manager is anyone with people reporting to them in Users." />;
  const noActions = d.items.every((m) => m.overdueActions === null);
  return (
    <div className="an-table-wrap">
      {noActions ? <p className="an-notice">{NO_ACTIONS}</p> : null}
      <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
        <caption className="ga-visually-hidden">Managers and their teams' figures</caption>
        <thead>
          <tr>
            <th scope="col">Manager</th>
            <th scope="col">Region</th>
            <th scope="col" className="an-num">Team</th>
            <th scope="col" className="an-num">Audits</th>
            <th scope="col" className="an-num">Average score</th>
            <th scope="col" className="an-num">Overdue actions</th>
            <th scope="col" className="an-num">Repeat failures</th>
          </tr>
        </thead>
        <tbody>
          {d.items.map((m) => (
            <tr key={m.managerId}>
              <th scope="row">
                <Link to={pageLink(root, `management/managers/${m.managerId}`, search.replace(/^\?/, ""))}>{m.managerName}</Link>
              </th>
              <td>{m.region?.name ?? "No region"}</td>
              <td className="an-num">{m.teamSize}</td>
              <td className="an-num">{m.audits}</td>
              <td className="an-num">{pct(m.averageScore)}</td>
              <td className="an-num">{num(m.overdueActions)}</td>
              <td className="an-num">{num(m.repeatFailures)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Contracts() {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const q = query({});
  // Without Actions access the service answers 403 with a message that says so.
  const result = useResource((signal) => analyticsFetch<ContractsOut>(apiClient, "/management/contracts", { query: q, signal }), q);
  const d = result.data;
  if (result.status === "error" && !d) return <ErrorPanel title="Contracts could not be loaded" message={result.message} onRetry={result.reload} />;
  if (!d) return <Spinner label="Loading contracts" />;
  if (!d.items.length) return <EmptyState title="No third party actions" description="Actions assigned to third parties appear here by their organisation." />;
  return (
    <div className="an-table-wrap">
      <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
        <caption className="ga-visually-hidden">Third party organisations' actions</caption>
        <thead>
          <tr>
            <th scope="col">Organisation</th>
            <th scope="col" className="an-num">Actions assigned</th>
            <th scope="col" className="an-num">Closed on time</th>
            <th scope="col" className="an-num">Overdue</th>
            <th scope="col" className="an-num">Average days to close</th>
          </tr>
        </thead>
        <tbody>
          {d.items.map((c) => (
            <tr key={c.organisation}>
              <th scope="row">{c.organisation}</th>
              <td className="an-num">{c.assigned}</td>
              <td className="an-num">{c.closedOnTime}</td>
              <td className="an-num">{c.overdue}</td>
              <td className="an-num">{days(c.averageDaysToClose)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FigureList({ label, figures }: { label: string; figures: Figures }) {
  return (
    <div role="group" aria-label={label}>
    <dl className="an-figures">
      {(
        [
          ["Average score", pct(figures.averageScore)],
          ["Failure rate", pct(figures.failureRate)],
          ["Actions closed on time", pct(figures.onTimeClosure)],
        ] as [string, string][]
      ).map(([name, value]) => (
        <div key={name} className="an-figures__item">
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
    </div>
  );
}

const diffs = (d: Differences | null) => d ?? { averageScore: null, failureRate: null, onTimeClosure: null };

function Benchmarking() {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const q = query({});
  const result = useResource((signal) => analyticsFetch<BenchmarkingOut>(apiClient, "/management/benchmarking", { query: q, signal }), q);
  const d = result.data;
  if (result.status === "error" && !d) return <ErrorPanel title="Benchmarking could not be loaded" message={result.message} onRetry={result.reload} />;
  if (!d) return <Spinner label="Loading benchmarking" />;
  return (
    <>
      <h2 className="an-subhead">All locations</h2>
      <FigureList label="All locations" figures={d.tenant} />
      {d.tenant.onTimeClosure === null && d.items.every((r) => r.figures.onTimeClosure === null) ? <p className="an-notice">{NO_ON_TIME}</p> : null}
      {(d.total ?? 0) > d.items.length ? (
        <p className="an-notice">{`Showing ${d.items.length.toLocaleString("en-GB")} of ${(d.total ?? 0).toLocaleString("en-GB")} locations, in name order. The figures for all locations and each region include every location.`}</p>
      ) : null}
      {!d.items.length ? (
        <EmptyState title="No audits for these filters" description="Change the filters to compare locations." />
      ) : (
        <div className="an-table-wrap">
          <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
            <caption className="ga-visually-hidden">Each location against all locations and its region</caption>
            <thead>
              <tr>
                <th scope="col">Location</th>
                <th scope="col">Region</th>
                <th scope="col" className="an-num">Audits</th>
                <th scope="col" className="an-num">Average score</th>
                <th scope="col" className="an-num">Average score against all</th>
                <th scope="col" className="an-num">Average score against region</th>
                <th scope="col" className="an-num">Failure rate</th>
                <th scope="col" className="an-num">Failure rate against all</th>
                <th scope="col" className="an-num">Closed on time</th>
                <th scope="col" className="an-num">Closed on time against all</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((r) => (
                <tr key={r.locationId}>
                  <th scope="row">{r.locationName ?? "Unnamed"}</th>
                  <td>{r.region?.name ?? "No region"}</td>
                  <td className="an-num">{r.audits}</td>
                  <td className="an-num">{pct(r.figures.averageScore)}</td>
                  <td className="an-num">{difference(r.tenantDifference.averageScore)}</td>
                  <td className="an-num">{difference(diffs(r.regionDifference).averageScore)}</td>
                  <td className="an-num">{pct(r.figures.failureRate)}</td>
                  <td className="an-num">{difference(r.tenantDifference.failureRate)}</td>
                  <td className="an-num">{pct(r.figures.onTimeClosure)}</td>
                  <td className="an-num">{difference(r.tenantDifference.onTimeClosure)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

/** One manager's figures per location (FR-009-14 drill down). */
export function ManagerPage({ root }: { root: string }) {
  const { managerId = "" } = useParams();
  const { apiClient } = useHost();
  const { query, search } = useFilters();
  const q = query({});
  const valid = /^[0-9a-f]{32}$/.test(managerId);
  const result = useResource(
    (signal) =>
      valid
        ? analyticsFetch<ManagerLocationsOut>(apiClient, `/management/managers/${managerId}/locations`, { query: q, signal })
        : Promise.reject(new Error("invalid")),
    `${managerId}${q}`,
  );
  const d = result.data;
  const back = <Link to={pageLink(root, "management", search.replace(/^\?/, ""))}>Back to the management view</Link>;
  return (
    <FullOnly root={root} title={d ? `${d.managerName}'s team by location` : "Manager's team by location"}>
      <p>{back}</p>
      {!valid ? (
        <EmptyState title="Manager not found" />
      ) : result.status === "error" && !d ? (
        <ErrorPanel title="The manager's locations could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !d ? (
        <Spinner label="Loading the manager's locations" />
      ) : !d.items.length ? (
        <EmptyState title="No audits by this team for these filters" />
      ) : (
        <div className="an-table-wrap">
          {d.items.every((r) => r.overdueActions === null) ? <p className="an-notice">{NO_ACTIONS}</p> : null}
          <table className="ga-table" aria-busy={result.status === "loading" || undefined}>
            <caption className="ga-visually-hidden">{`${d.managerName}'s team figures by location`}</caption>
            <thead>
              <tr>
                <th scope="col">Location</th>
                <th scope="col" className="an-num">Audits</th>
                <th scope="col" className="an-num">Average score</th>
                <th scope="col" className="an-num">Overdue actions</th>
                <th scope="col" className="an-num">Repeat failures</th>
              </tr>
            </thead>
            <tbody>
              {d.items.map((r) => (
                <tr key={r.locationId}>
                  <th scope="row">{r.locationName ?? "Unnamed"}</th>
                  <td className="an-num">{r.audits}</td>
                  <td className="an-num">{pct(r.averageScore)}</td>
                  <td className="an-num">{num(r.overdueActions)}</td>
                  <td className="an-num">{num(r.repeatFailures)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </FullOnly>
  );
}
