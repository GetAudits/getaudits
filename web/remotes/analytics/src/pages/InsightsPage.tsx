import { useHost } from "@getaudits/host-contract";
import { EmptyState, ErrorPanel, Spinner, Status } from "@getaudits/ui-kit";
import { Card } from "@getaudits/ui-parts/card";
import { BarChart } from "@getaudits/ui-parts/charts";
import { BarList } from "../shared/BarList";
import { ColumnChart } from "@getaudits/ui-parts/column-chart";
import { LineChart } from "../shared/LineChart";
import { Meter } from "../shared/Meter";
import { Stat } from "../shared/Stat";
import type { ReactNode } from "react";
import { Link, useParams } from "react-router";
import { analyticsFetch } from "../api/client";
import type {
  ActionInsights,
  AuditInsights,
  Group,
  LocationInsights,
  OccurrenceFigures,
  OccurrenceGroup,
  ScheduleInsights,
} from "../api/generated/analytics/types.gen";
import { useFilters } from "../filters/useFilters";
import { pageLink } from "../home/panels";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day, num, pct } from "../shared/format";
import { useResource } from "../shared/useResource";

export const INSIGHTS = [
  { kind: "audits", label: "Audits" },
  { kind: "actions", label: "Actions" },
  { kind: "schedules", label: "Schedules" },
  { kind: "locations", label: "Locations" },
] as const;
type Kind = (typeof INSIGHTS)[number]["kind"];
const SERVICE_NAMES: Record<string, string> = { actions: "Actions", schedules: "Schedules", platform: "Locations" };

function Figures({ items }: { items: [string, ReactNode][] }) {
  return (
    <div className="an-stats">
      {items.map(([label, value]) => (
        <Stat key={label} label={label} value={value} />
      ))}
    </div>
  );
}

function Table<T>({
  caption,
  head,
  rows,
  rowKey,
  cells,
  textColumns = [],
}: {
  caption: string;
  head: string[];
  /** Columns after the first that hold words, not numbers, so they keep the start alignment. */
  textColumns?: number[];
  rows: T[];
  rowKey: (row: T, i: number) => string;
  cells: (row: T) => ReactNode[];
}) {
  if (rows.length === 0) return <EmptyState title={`${caption}: no data for these filters`} />;
  return (
    <div className="an-table-wrap">
      <table className="ga-table">
        <caption>{caption}</caption>
        <thead>
          <tr>
            {head.map((h, i) => (
              <th key={h} scope="col" className={i === 0 || textColumns.includes(i) ? undefined : "an-num"}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => {
            const [first, ...rest] = cells(row);
            return (
              <tr key={rowKey(row, i)}>
                <th scope="row">{first}</th>
                {rest.map((c, j) => (
                  // Cells are positional and fixed for the table.
                  <td key={head[j + 1]} className={textColumns.includes(j + 1) ? undefined : "an-num"}>
                    {c}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const NONE = "No data for these filters.";
/** "4 Jan" under a column; the week starts on that day. */
const weekShort = (iso: string) => day(iso).replace(/ \d{4}$/, "");

/** Groups by average score, lowest score in the fail colour, with how many audits it rests on. */
const scoreList = (title: string, groups: Group[]) => (
  <Card title={title}>
    {groups.length ? (
      <BarList
        label={title}
        items={groups.map((g) => ({
          id: g.id,
          label: g.name ?? "Unnamed",
          note: `${g.completed} ${g.completed === 1 ? "audit" : "audits"}`,
          text: pct(g.averageScore),
          share: g.averageScore,
          low: g.averageScore !== null && g.averageScore < 70,
        }))}
      />
    ) : (
      <p className="an-notice">{NONE}</p>
    )}
  </Card>
);

function AuditsView({ d }: { d: AuditInsights }) {
  return (
    <>
      <Figures
        items={[
          ["Audits completed", d.weekly.reduce((n, w) => n + w.completed, 0)],
          ["Failed audits", pct(d.failedShare)],
          ["90% and above", d.bands.above90],
          ["70% to 89%", d.bands.from70To89],
          ["Below 70%", d.bands.below70],
          ...(d.inProgress === null || d.inProgress === undefined ? [] : ([["In progress", d.inProgress]] as [string, ReactNode][])),
        ]}
      />
      <div className="an-panels">
        <Card title="Average score by week">
          <LineChart
            title="Average score by week"
            titleHidden
            fit
            max={100}
            format={pct}
            periodHeader="Week starting"
            labels={d.weekly.map((w) => day(w.week))}
            series={[{ name: "Average score", points: d.weekly.map((w) => w.averageScore) }]}
            emptyText={NONE}
          />
        </Card>
        <Card title="Audits completed by week">
          <ColumnChart
            title="Audits completed by week"
            data={d.weekly.map((w) => ({ label: day(w.week), short: weekShort(w.week), value: w.completed }))}
            emptyText={NONE}
          />
        </Card>
        {scoreList("By company", d.byCompany)}
        {scoreList("By checklist", d.byChecklist)}
      </div>
    </>
  );
}

function ActionsView({ d }: { d: ActionInsights }) {
  return (
    <>
      <Figures
        items={[
          ["Raised", d.weekly.reduce((n, w) => n + w.raised, 0)],
          ["Closed", d.weekly.reduce((n, w) => n + w.closed, 0)],
          ["Repeat actions", d.repeat],
        ]}
      />
      <Card title="Raised and closed by week">
        <LineChart
          title="Raised and closed by week"
          titleHidden
          periodHeader="Week starting"
          labels={d.weekly.map((w) => day(w.week))}
          series={[
            { name: "Raised", points: d.weekly.map((w) => w.raised) },
            { name: "Closed", points: d.weekly.map((w) => w.closed) },
          ]}
          emptyText={NONE}
        />
      </Card>
      <Table
        caption="By priority"
        head={["Priority", "Open", "Overdue", "Average days to close"]}
        rows={d.byPriority}
        rowKey={(p, i) => p.priority ?? `none-${i}`}
        cells={(p) => [p.priority ?? "No priority", p.open, p.overdue, num(p.averageDaysToClose)]}
      />
      <BarChart
        title="Locations with the most open actions"
        labelHeader="Location"
        valueLabel="Open actions"
        data={d.topLocations.map((l) => ({ label: l.name ?? "No location", value: l.open }))}
      />
    </>
  );
}

const occurrenceCells = (name: string | null | undefined, f: OccurrenceFigures): ReactNode[] => [
  name ?? "Unnamed",
  f.planned,
  f.completedOnTime,
  f.completedLate,
  f.missed,
  f.skipped,
  <Meter key="rate" value={f.completionRate} />,
];
const OCCURRENCE_HEAD = ["Planned", "On time", "Late", "Missed", "Skipped", "Completion rate"];

function SchedulesView({ d }: { d: ScheduleInsights }) {
  const t = d.totals;
  const grouped = (caption: string, first: string, rows: OccurrenceGroup[]) => (
    <Table caption={caption} head={[first, ...OCCURRENCE_HEAD]} rows={rows} rowKey={(g, i) => g.id ?? `none-${i}`} textColumns={[6]} cells={(g) => occurrenceCells(g.name, g)} />
  );
  return (
    <>
      <Figures
        items={[
          ["Planned", t.planned],
          ["Completed on time", t.completedOnTime],
          ["Completed late", t.completedLate],
          ["Missed", t.missed],
          ["Skipped", t.skipped],
          ["Completion rate", pct(t.completionRate)],
        ]}
      />
      {grouped("By location", "Location", d.byLocation)}
      {grouped("By checklist", "Checklist", d.byChecklist)}
      <BarChart
        title="Locations with the most missed occurrences"
        labelHeader="Location"
        valueLabel="Missed"
        data={d.mostMissed.map((g) => ({ label: g.name ?? "Unnamed", value: g.missed }))}
      />
    </>
  );
}

function LocationsView({ d }: { d: LocationInsights }) {
  return (
    <>
      {d.unavailable.length ? (
        <p className="an-notice" role="status">
          Not available right now: {d.unavailable.map((s) => SERVICE_NAMES[s] ?? s).join(", ")}. Those columns show No data.
        </p>
      ) : null}
      <Table
        caption="Locations, not audited first"
        head={["Location", "Status", "Audits completed", "Average score", "Last audit", "Open actions", "Missed occurrences"]}
        rows={d.items}
        rowKey={(l) => l.locationId}
        textColumns={[1, 3, 4]}
        cells={(l) => [
          l.name ?? "Unnamed",
          l.audited ? <Status tone="ok">Audited</Status> : <Status tone="bad">Not audited</Status>,
          l.completed,
          <Meter key="score" value={l.averageScore} low={(l.averageScore ?? 100) < 70} />,
          l.lastAuditDate ? day(l.lastAuditDate) : "Never",
          num(l.openActions),
          num(l.missedOccurrences),
        ]}
      />
    </>
  );
}

function Loaded<T>({ kind, render }: { kind: Kind; render: (d: T) => ReactNode }) {
  const { apiClient } = useHost();
  const { query } = useFilters();
  const q = query({});
  const result = useResource((signal) => analyticsFetch<T>(apiClient, `/insights/${kind}`, { query: q, signal }), `${kind}${q}`);
  if (result.status === "error" && !result.data) {
    return <ErrorPanel title="These insights could not be loaded" message={result.message} onRetry={result.reload} />;
  }
  if (!result.data) return <Spinner label="Loading the insights" />;
  // Figures from the last load stay while new ones load, marked busy (CodeAnt, PR #369).
  return <div aria-busy={result.status === "loading" || undefined}>{render(result.data)}</div>;
}

/** Audit, action, schedule and location insights for the filters (FR-007-25 to 28). */
export function InsightsPage({ root }: { root: string }) {
  const raw = useParams().kind;
  const { search } = useFilters();
  const kind = INSIGHTS.find((i) => i.kind === raw)?.kind;
  const label = INSIGHTS.find((i) => i.kind === kind)?.label;
  return (
    <AnalyticsPage title={label ? `${label} insights` : "Insights"} description={kind ? "Figures for the chosen filters, one module at a time." : undefined}>
      <nav aria-label="Insights" className="an-subnav">
        <ul>
          {INSIGHTS.map((i) => (
            <li key={i.kind}>
              <Link to={pageLink(root, `insights/${i.kind}`, new URLSearchParams(search).toString())} aria-current={i.kind === kind ? "page" : undefined}>
                {i.label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {kind === "audits" ? <Loaded<AuditInsights> key={kind} kind={kind} render={(d) => <AuditsView d={d} />} /> : null}
      {kind === "actions" ? <Loaded<ActionInsights> key={kind} kind={kind} render={(d) => <ActionsView d={d} />} /> : null}
      {kind === "schedules" ? <Loaded<ScheduleInsights> key={kind} kind={kind} render={(d) => <SchedulesView d={d} />} /> : null}
      {kind === "locations" ? <Loaded<LocationInsights> key={kind} kind={kind} render={(d) => <LocationsView d={d} />} /> : null}
      {kind ? null : <EmptyState title="Page not found" action={<Link to={pageLink(root, "insights/audits", "")}>Go to audit insights</Link>} />}
    </AnalyticsPage>
  );
}
