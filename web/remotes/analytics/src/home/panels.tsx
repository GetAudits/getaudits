import { DateTimeText, EmptyState } from "@getaudits/ui-kit";
import { Card } from "@getaudits/ui-parts/card";
import { BarList } from "../shared/BarList";
import { ColumnChart } from "@getaudits/ui-parts/column-chart";
import { periodLabel, pct } from "../shared/format";
import { LineChart } from "../shared/LineChart";
import { Stat } from "../shared/Stat";
import type { ReactNode } from "react";
import { Link } from "react-router";
import type { HomeOut } from "../api/generated/analytics/types.gen";

/** Home panel ids, in the service's default order (007 plan A13, 023), with their titles. */
export const PANEL_TITLES: Record<string, string> = {
  score_trend: "Score and audits by month",
  locations_attention: "Lowest locations",
  my_actions: "My actions",
  my_upcoming: "My upcoming audits",
  top_failures: "Most failed questions",
  checklist_scores: "Checklist scores",
  score_summary: "Audits by score",
  audits_summary: "Audits by status",
  start: "Start audit button",
};

/** Below this a score is drawn in the fail colour, as the "Below 70%" band says. */
const LOW = 70;

/** A panel is a summary: its link opens the full list. */
const SHORT_LIST = 5;

/** The months to draw: from the first with an audit, and never fewer than six. */
export function monthsToShow<T extends { completed: number }>(points: T[]): T[] {
  const first = points.findIndex((p) => p.completed > 0);
  return first < 0 ? points : points.slice(Math.max(0, Math.min(first, points.length - 6)));
}

export const titleOf = (id: string) => PANEL_TITLES[id] ?? id;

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

const NO_COMPLETED = "No completed audits in this period.";

/** Each panel's one link, shown in its header (016 FR-016-06); same targets as 007. */
const PANEL_LINKS: Record<string, (p: PanelProps) => { to: string; label: string }> = {
  my_upcoming: () => ({ to: "/schedules", label: "See the schedule" }),
  my_actions: () => ({ to: "/actions/mine", label: "See all my actions" }),
  audits_summary: ({ root, search }) => ({ to: pageLink(root, "summary", search), label: "Open summary" }),
  score_summary: ({ root, search }) => ({ to: pageLink(root, "performance", search), label: "Open performance" }),
  checklist_scores: ({ root, search }) => ({ to: pageLink(root, "summary", search, { groupBy: "checklist" }), label: "Scores by checklist" }),
  locations_attention: ({ root, search }) => ({ to: pageLink(root, "summary", search, { groupBy: "location" }), label: "Scores by location" }),
  top_failures: ({ root, search }) => ({ to: pageLink(root, "dashboard", search, { failedOnly: "true" }), label: "See failed answers" }),
};

/** "+12% against the previous period" for the completed tile; null means nothing to compare. */
function percentChange(value: number | null | undefined): string {
  if (value === null || value === undefined) return "No earlier data";
  if (value === 0) return "No change";
  return `${value > 0 ? "+" : ""}${value}% against the previous period`;
}

/** The figures that open Home (016 FR-016-08): the average score leads (023). */
export function HomeFigures({ home }: { home: HomeOut }) {
  const { current, completedChange } = home.auditsSummary;
  const s = home.scoreSummary;
  const points = change(s.change, "points");
  return (
    <div className="an-stats">
      <Stat
        label="Average score"
        value={pct(s.averageScore)}
        change={s.change ? `${points} against the previous period` : points}
        score={s.averageScore ?? null}
      />
      <Stat label="Completed" value={current.completed} change={percentChange(completedChange)} />
      <Stat label="In progress" value={current.inProgress} change="Started, not submitted" />
      <Stat label="Missed" value={current.missed ?? "Not available"} change="Scheduled, not done" />
    </div>
  );
}

/** One row of a panel: a name, a line about it and what to do next. */
function Row({ title, meta, to, action, about }: { title: string; meta: ReactNode; to: string; action: string; about: string }) {
  return (
    <li className="an-rows__row">
      <div className="an-rows__text">
        <strong>{title}</strong>
        <p>{meta}</p>
      </div>
      <Link className="ga-button ga-button--secondary ga-button--sm" to={to} aria-label={`${action} ${about}`}>
        {action}
      </Link>
    </li>
  );
}

function MyUpcoming({ home }: PanelProps) {
  const items = home.myUpcoming ?? [];
  if (!items.length) return <p className="an-notice">No audits are planned for you in the next 7 days.</p>;
  return (
    <ul className="an-rows">
      {items.slice(0, SHORT_LIST).map((o) => {
        const name = `${o.checklistName ?? "Checklist"} at ${o.locationName ?? "location"}`;
        const going = o.status === "in_progress";
        return (
          <Row
            key={o.id}
            title={name}
            meta={
              <>
                <DateTimeText value={o.startsAt} timeZone={o.timeZone} />
                {going ? ", in progress" : null}
              </>
            }
            to={`/audits/start?occurrence=${o.id}&locationId=${o.locationId}&checklistId=${o.checklistId}`}
            action={going ? "Continue" : "Start"}
            about={name}
          />
        );
      })}
    </ul>
  );
}

const DAY = 24 * 60 * 60 * 1000;

/** "2 days late", or "Overdue" on the first day or when the due time is not known. */
export function lateness(dueAt: string | null, now: number): string {
  const days = dueAt ? Math.floor((now - Date.parse(dueAt)) / DAY) : 0;
  if (!(days >= 1)) return "Overdue";
  return `${days} ${days === 1 ? "day" : "days"} late`;
}

function MyActions({ home }: PanelProps) {
  const items = home.myActions ?? [];
  if (!items.length) return <p className="an-notice">You have no open actions.</p>;
  return (
    <ul className="an-rows">
      {items.slice(0, SHORT_LIST).map((a) => (
        <Row
          key={a.actionId}
          title={a.title ?? "Action"}
          meta={
            <>
              {[a.number, a.locationName].filter(Boolean).join(", ")}
              {a.overdue ? <strong className="an-overdue"> {lateness(a.dueAt, Date.now())}</strong> : null}
            </>
          }
          to={`/actions/${a.actionId}`}
          action="Open"
          about={`${a.number}: ${a.title ?? "Action"}`}
        />
      ))}
    </ul>
  );
}

const share = (value: number, total: number) => (total > 0 ? (value / total) * 100 : 0);

function AuditsSummary({ home }: PanelProps) {
  const { current } = home.auditsSummary;
  const rows: [string, number | null | undefined][] = [
    ["Completed", current.completed],
    ["In progress", current.inProgress],
    ["Scheduled", current.scheduled],
    ["Missed", current.missed],
  ];
  const top = Math.max(...rows.map(([, v]) => v ?? 0));
  return (
    <BarList
      label="Audits by status"
      items={rows.map(([label, v]) => ({
        id: label,
        label,
        text: v === null || v === undefined ? "Not available" : String(v),
        share: share(v ?? 0, top),
        low: label === "Missed",
      }))}
    />
  );
}

function ScoreSummary({ home }: PanelProps) {
  const s = home.scoreSummary;
  const total = s.above90 + s.from70To89 + s.below70;
  const gap = s.locationsNotAudited;
  return (
    <>
      {total ? (
        <BarList
          label="Audits by score"
          items={[
            { id: "high", label: "90% and above", text: String(s.above90), share: share(s.above90, total) },
            { id: "mid", label: "70% to 89%", text: String(s.from70To89), share: share(s.from70To89, total) },
            { id: "low", label: "Below 70%", text: String(s.below70), share: share(s.below70, total), low: true },
          ]}
        />
      ) : (
        <p className="an-notice">{NO_COMPLETED}</p>
      )}
      <p className="an-panel__note">
        {gap === null || gap === undefined
          ? "The number of locations not audited is not available."
          : gap === 0
            ? "Every location was audited in this period."
            : `${gap} ${gap === 1 ? "location was" : "locations were"} not audited in this period.`}
      </p>
    </>
  );
}

/** Two charts side by side: the average score and the completed audits, up to 12 months. */
function Months({ home, root, search }: PanelProps) {
  const points = monthsToShow(home.scoreTrend);
  const labels = points.map((p) => periodLabel(p.month, "month"));
  return (
    <>
      <Card title="Average score by month" className="an-panel" action={<Link to={pageLink(root, "trends", search)}>Open trends</Link>}>
        <LineChart
          title="Average score by month"
          titleHidden
          fit
          max={100}
          format={pct}
          periodHeader="Month"
          labels={labels}
          series={[{ name: "Average score", points: points.map((p) => p.averageScore) }]}
          emptyText={NO_COMPLETED}
        />
      </Card>
      <Card title="Completed audits by month" className="an-panel" action={<Link to={pageLink(root, "summary", search)}>Open the audit summary</Link>}>
        <ColumnChart
          title="Completed audits by month"
          data={points.map((p, i) => ({ label: labels[i]!, short: labels[i]!.slice(0, 3), value: p.completed }))}
          emptyText={NO_COMPLETED}
        />
      </Card>
    </>
  );
}

const scoreItem = (id: string, label: string, score: number | null) => ({
  id,
  label,
  text: pct(score),
  share: score,
  low: score !== null && score < LOW,
});

function ChecklistScores({ home }: PanelProps) {
  if (!home.checklistScores.length) return <p className="an-notice">{NO_COMPLETED}</p>;
  return (
    <BarList
      label="Average score by checklist, lowest first"
      items={home.checklistScores.slice(0, SHORT_LIST).map((c) => scoreItem(c.checklistId, c.checklistName ?? "Checklist", c.averageScore))}
    />
  );
}

function LocationsAttention({ home }: PanelProps) {
  if (!home.locationsAttention.length) return <p className="an-notice">{NO_COMPLETED}</p>;
  return (
    <BarList
      label="Lowest average scores by location"
      items={home.locationsAttention.slice(0, SHORT_LIST).map((l) => scoreItem(l.locationId, l.locationName ?? "Location", l.averageScore))}
    />
  );
}

function TopFailures({ home }: PanelProps) {
  if (!home.topFailures.length) return <p className="an-notice">No failed answers in this period.</p>;
  return (
    <BarList
      label="Questions failed most often"
      items={home.topFailures.slice(0, SHORT_LIST).map((f) => ({
        id: `${f.checklistId}-${f.questionId}`,
        label: f.questionText ?? "Question",
        note: f.checklistName ?? "Checklist",
        text: `${f.failed} of ${f.answered}`,
        share: f.failureRate,
        low: true,
      }))}
    />
  );
}

const PANELS: Record<string, (props: PanelProps) => ReactNode> = {
  my_upcoming: MyUpcoming,
  my_actions: MyActions,
  audits_summary: AuditsSummary,
  score_summary: ScoreSummary,
  checklist_scores: ChecklistScores,
  locations_attention: LocationsAttention,
  top_failures: TopFailures,
};

/** One panel by id. `start` is not one: it shows as the button in the page header. */
export function Panel({ id, ...props }: PanelProps & { id: string }) {
  if (id === "score_trend") return <Months {...props} />;
  const Body = PANELS[id];
  const link = PANEL_LINKS[id]?.(props);
  return (
    <Card title={titleOf(id)} className="an-panel" action={link ? <Link to={link.to}>{link.label}</Link> : undefined}>
      {Body ? <Body {...props} /> : <EmptyState title="This panel is not available" />}
    </Card>
  );
}
