import { BarChart, DateTimeText, EmptyState, LineChart } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { HomeOut } from "../api/generated/analytics/types.gen";

/** Home panel ids, in the service's default order (007 plan A13), with their titles. */
export const PANEL_TITLES: Record<string, string> = {
  start: "Start audit",
  my_upcoming: "My upcoming audits",
  my_actions: "My open actions",
  audits_summary: "Audits summary",
  score_summary: "Score summary",
  score_trend: "Score trend",
  checklist_scores: "Checklist scores",
  locations_attention: "Locations needing attention",
  top_failures: "Top failures",
};

export const titleOf = (id: string) => PANEL_TITLES[id] ?? id;

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "No data" : `${v}%`);

/** "+5 points" style change against the previous period; null means nothing to compare. */
export function change(value: number | null | undefined, unit: string): string {
  if (value === null || value === undefined) return "No earlier data";
  if (value === 0) return "No change";
  return `${value > 0 ? "+" : ""}${value} ${unit}`;
}

/** `root` + `path` with the page's filters (`search`, no "?") and `extra` set on top. */
export function pageLink(root: string, path: string, search: string, extra: Record<string, string> = {}): string {
  const params = new URLSearchParams(search);
  for (const [key, value] of Object.entries(extra)) params.set(key, value);
  const text = params.toString();
  return `${root}${path}${text ? `?${text}` : ""}`;
}

type PanelProps = { home: HomeOut; root: string; search: string };

function Figures({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="an-figures">
      {items.map(([label, value]) => (
        <div key={label} className="an-figures__item">
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function More({ to, children }: { to: string; children: ReactNode }) {
  return (
    <p className="an-panel__more">
      <Link to={to}>{children}</Link>
    </p>
  );
}

function Start() {
  return (
    <p>
      <Link className="ga-button ga-button--primary an-start-link" to="/audits/start">
        Start audit
      </Link>
    </p>
  );
}

function MyUpcoming({ home }: PanelProps) {
  const items = home.myUpcoming ?? [];
  if (!items.length) return <p>No audits are planned for you in the next 7 days.</p>;
  return (
    <ul className="an-list">
      {items.map((o) => (
        <li key={o.id}>
          <Link to={`/audits/start?occurrence=${o.id}&locationId=${o.locationId}&checklistId=${o.checklistId}`}>
            {o.checklistName ?? "Checklist"} at {o.locationName ?? "location"}
          </Link>{" "}
          <DateTimeText value={o.startsAt} timeZone={o.timeZone} />
          {o.status === "in_progress" ? " (in progress)" : null}
        </li>
      ))}
    </ul>
  );
}

function MyActions({ home }: PanelProps) {
  const items = home.myActions ?? [];
  return (
    <>
      {items.length ? (
        <ul className="an-list">
          {items.map((a) => (
            <li key={a.actionId}>
              <Link to={`/actions/${a.actionId}`}>
                {a.number}: {a.title ?? "Action"}
              </Link>
              {a.overdue ? <strong className="an-overdue"> Overdue</strong> : null}
              {a.locationName ? ` at ${a.locationName}` : null}
            </li>
          ))}
        </ul>
      ) : (
        <p>You have no open actions.</p>
      )}
      <More to="/actions/mine">All my actions</More>
    </>
  );
}

function AuditsSummary({ home, root, search }: PanelProps) {
  const { current, completedChange } = home.auditsSummary;
  const count = (v: number | null | undefined) => (v === null || v === undefined ? "Not available" : String(v));
  return (
    <>
      <Figures
        items={[
          ["Total", current.total],
          ["Completed", `${current.completed} (${change(completedChange, "against the previous period")})`],
          ["In progress", current.inProgress],
          ["Missed", count(current.missed)],
          ["Scheduled", count(current.scheduled)],
        ]}
      />
      <More to={pageLink(root, "summary", search)}>Open the summary</More>
    </>
  );
}

function ScoreSummary({ home, root, search }: PanelProps) {
  const s = home.scoreSummary;
  return (
    <>
      <Figures
        items={[
          ["Average score", `${pct(s.averageScore)} (${change(s.change, "points")})`],
          ["90% and above", s.above90],
          ["70% to 89%", s.from70To89],
          ["Below 70%", s.below70],
          ["Locations not audited", s.locationsNotAudited ?? "Not available"],
        ]}
      />
      <More to={pageLink(root, "performance", search)}>Open performance</More>
    </>
  );
}

function ScoreTrend({ home, root, search }: PanelProps) {
  const points = home.scoreTrend;
  return (
    <>
      <LineChart
        title="Average score by month"
        periodHeader="Month"
        labels={points.map((p) => p.month.slice(0, 7))}
        series={[{ name: "Average %", points: points.map((p) => p.averageScore) }]}
      />
      <BarChart
        title="Completed audits by month"
        labelHeader="Month"
        valueLabel="Completed"
        data={points.map((p) => ({ label: p.month.slice(0, 7), value: p.completed }))}
      />
      <More to={pageLink(root, "trends", search)}>Open trends</More>
    </>
  );
}

function ChecklistScores({ home, root, search }: PanelProps) {
  return (
    <>
      <BarChart
        title="Average score by checklist, lowest first"
        labelHeader="Checklist"
        valueLabel="Average %"
        max={100}
        data={home.checklistScores.map((c) => ({ id: c.checklistId, label: c.checklistName ?? "Checklist", value: c.averageScore }))}
      />
      <More to={pageLink(root, "summary", search, { groupBy: "checklist" })}>Scores by checklist</More>
    </>
  );
}

function LocationsAttention({ home, root, search }: PanelProps) {
  return (
    <>
      <BarChart
        title="Lowest average scores by location"
        labelHeader="Location"
        valueLabel="Average %"
        max={100}
        data={home.locationsAttention.map((l) => ({ id: l.locationId, label: l.locationName ?? "Location", value: l.averageScore }))}
      />
      <More to={pageLink(root, "summary", search, { groupBy: "location" })}>Scores by location</More>
    </>
  );
}

function TopFailures({ home, root, search }: PanelProps) {
  if (!home.topFailures.length) return <p>No failed answers in this period.</p>;
  return (
    <>
      <table className="an-table">
        <caption className="ga-visually-hidden">Questions failed most often</caption>
        <thead>
          <tr>
            <th scope="col">Question</th>
            <th scope="col">Checklist</th>
            <th scope="col">Failed</th>
            <th scope="col">Failure rate</th>
          </tr>
        </thead>
        <tbody>
          {home.topFailures.map((f) => (
            <tr key={`${f.checklistId}-${f.questionId}`}>
              <th scope="row">{f.questionText ?? "Question"}</th>
              <td>{f.checklistName ?? "Checklist"}</td>
              <td>
                {f.failed} of {f.answered}
              </td>
              <td>{f.failureRate}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <More to={pageLink(root, "dashboard", search, { failedOnly: "true" })}>Open the dashboard, failed answers</More>
    </>
  );
}

const PANELS: Record<string, (props: PanelProps) => ReactNode> = {
  start: Start,
  my_upcoming: MyUpcoming,
  my_actions: MyActions,
  audits_summary: AuditsSummary,
  score_summary: ScoreSummary,
  score_trend: ScoreTrend,
  checklist_scores: ChecklistScores,
  locations_attention: LocationsAttention,
  top_failures: TopFailures,
};

export function Panel({ id, ...props }: PanelProps & { id: string }) {
  const Body = PANELS[id];
  const headingId = `an-panel-${id}`;
  return (
    <section className="an-panel" aria-labelledby={headingId}>
      <h2 id={headingId} className="an-panel__title">
        {titleOf(id)}
      </h2>
      {Body ? <Body {...props} /> : <EmptyState title="This panel is not available" />}
    </section>
  );
}
