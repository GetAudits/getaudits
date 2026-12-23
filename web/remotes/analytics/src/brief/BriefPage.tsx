import { useCan, useHost } from "@getaudits/host-contract";
import { DateTimeText, ErrorPanel, Instrument, Skeleton } from "@getaudits/ui-kit";
import { Stat } from "../shared/Stat";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { BriefOut } from "../api/generated/analytics/types.gen";
import { AUDITS_CREATE } from "../features";
import { useResource } from "../shared/useResource";

/**
 * The Brief (015 T3; FR-015-02 to 06): what needs the user today and how things stand, in the
 * order the spec gives. Lists the user may not see, or whose service is down, are left out.
 */

/** Good morning before 12:00, Good afternoon before 18:00, Good evening otherwise (FR-015-02). */
export function greeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/** The local date as `YYYY-MM-DD`, for the `time` element. */
function isoDay(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const SERVICE_NAMES: Record<string, string> = { audits: "Audits", schedules: "Schedules" };

function joinNames(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

type GroupProps = {
  id: string;
  title: string;
  total: number;
  shown: number;
  more: { to: string; noun: string };
  children: ReactNode;
};

function Group({ id, title, total, shown, more, children }: GroupProps) {
  return (
    <div className="an-brief__group">
      <h3 id={id} className="an-brief__group-title">
        {title}
      </h3>
      <ul className="an-brief__list" aria-labelledby={id}>
        {children}
      </ul>
      {total > shown ? (
        <p className="an-brief__more">
          <Link to={more.to}>{`See all ${total} ${more.noun}`}</Link>
        </p>
      ) : null}
    </div>
  );
}

function points(change: number): string {
  if (change === 0) return "No change on the 30 days before";
  return `${change > 0 ? "+" : ""}${change} points on the 30 days before`;
}

function Position({ brief, root }: { brief: BriefOut; root: string }) {
  const p = brief.position;
  const scored = typeof p.averageScore === "number";
  const parts: string[] = [];
  if (scored) {
    parts.push(p.change === null || p.change === undefined ? "Nothing earlier to compare" : points(p.change));
    parts.push(`${p.completed} ${p.completed === 1 ? "audit" : "audits"} completed`);
    if (p.attention?.averageScore !== null && p.attention?.averageScore !== undefined) {
      parts.push(`${p.attention.locationName ?? "One location"} needs attention, at ${p.attention.averageScore}%`);
    }
  }
  return (
    <section className="an-brief__position" aria-labelledby="brief-position">
      <h2 id="brief-position" className="an-brief__heading">
        The position
      </h2>
      {scored ? (
        <div className="an-brief__figure">
          <Instrument value={p.averageScore} size="lg" />
          <p className="an-brief__sentence">{`Average score over the last 30 days. ${parts.join(". ")}.`}</p>
        </div>
      ) : (
        <p className="an-brief__sentence">No audits were completed in the last 30 days.</p>
      )}
      <p className="an-brief__more">
        <Link to={root}>Open analytics</Link>
      </p>
    </section>
  );
}

function NeedsYou({ brief, canStart }: { brief: BriefOut; canStart: boolean }) {
  const { actions, drafts, upcoming } = brief;
  const any = Boolean(actions?.items.length || drafts?.items.length || upcoming?.items.length);
  // A list that could not be loaded is unknown, not empty (review of #535).
  const partial = brief.unavailable.length > 0;
  return (
    <section className="an-brief__needs" aria-labelledby="brief-needs">
      <h2 id="brief-needs" className="an-brief__heading">
        Needs you
      </h2>
      {!any ? (
        // Compact and left aligned (016 FR-016-12): one short line and the start link.
        <div className="an-brief__clear">
          <p className="an-brief__clear-text">{partial ? "Nothing to show from the lists that loaded." : "Nothing needs you today."}</p>
          {canStart ? (
            <Link className="ga-button ga-button--primary" to="/audits/start">
              Start an audit
            </Link>
          ) : null}
        </div>
      ) : null}
      {actions?.items.length ? (
        <Group id="brief-actions" title="Your actions" total={actions.total} shown={actions.items.length} more={{ to: "/actions/mine", noun: "actions" }}>
          {actions.items.map((a) => (
            <li key={a.actionId} className="an-brief__row">
              <Link to={`/actions/${a.actionId}`}>
                {a.number}: {a.title ?? "Action"}
              </Link>
              <span className="an-brief__meta">
                {a.overdue ? <strong className="an-overdue">Overdue</strong> : null}
                {a.locationName ? <span>{a.locationName}</span> : null}
              </span>
            </li>
          ))}
        </Group>
      ) : null}
      {drafts?.items.length ? (
        <Group id="brief-drafts" title="Audits to finish" total={drafts.total} shown={drafts.items.length} more={{ to: "/audits", noun: "audits to finish" }}>
          {drafts.items.map((d) => (
            <li key={d.auditId} className="an-brief__row">
              <Link to={`/audits/${d.auditId}`}>
                {d.checklistName} at {d.locationName}
              </Link>
              <span className="an-brief__meta">
                {d.reopened ? <strong>Reopened</strong> : null}
                <span>
                  Last changed <DateTimeText value={d.updatedAt} timeZone={d.timeZone} />
                </span>
              </span>
            </li>
          ))}
        </Group>
      ) : null}
      {upcoming?.items.length ? (
        <Group id="brief-due" title="Audits due" total={upcoming.total} shown={upcoming.items.length} more={{ to: "/schedules", noun: "audits due" }}>
          {upcoming.items.map((o) => (
            <li key={o.id} className="an-brief__row">
              <Link to={`/audits/start?occurrence=${o.id}&locationId=${o.locationId}&checklistId=${o.checklistId}`}>
                {o.checklistName ?? "Checklist"} at {o.locationName ?? "location"}
              </Link>
              <span className="an-brief__meta">
                <DateTimeText value={o.startsAt} timeZone={o.timeZone} />
              </span>
            </li>
          ))}
        </Group>
      ) : null}
    </section>
  );
}

/**
 * The figure tiles under the greeting (016 FR-016-11): each list's full total, and the average
 * score with its ring. A list that could not be loaded has no tile (it is unknown, not zero).
 */
function BriefFigures({ brief }: { brief: BriefOut }) {
  const { actions, drafts, upcoming, position } = brief;
  return (
    <div className="an-stats an-brief__figures">
      {actions ? <Stat label="Your actions" value={actions.total} /> : null}
      {drafts ? <Stat label="Audits to finish" value={drafts.total} /> : null}
      {upcoming ? <Stat label="Audits due" value={upcoming.total} /> : null}
      {position ? (
        <Stat
          label="Average score"
          value={typeof position.averageScore === "number" ? `${position.averageScore}%` : "No data"}
          change={typeof position.change === "number" ? points(position.change) : "No earlier data"}
          score={position.averageScore ?? null}
        />
      ) : null}
    </div>
  );
}

export function BriefPage({ root }: { root: string }) {
  const { apiClient, session } = useHost();
  const canStart = useCan(AUDITS_CREATE);
  const brief = useResource((signal) => analyticsFetch<BriefOut>(apiClient, "/brief", { signal }), "brief");
  const now = new Date();
  const firstName = session.name.trim().split(/\s+/)[0] ?? "";
  const today = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(now);
  const missing = (brief.data?.unavailable ?? []).map((s) => SERVICE_NAMES[s] ?? s);
  return (
    <div className="an-brief">
      {/* The kit's page header, written out so the greeting and the date can be marked as
          changing with the clock: the visual suite masks them (014 plan A8). */}
      <div className="ga-page-header">
        <div>
          <h1 className="ga-page-header__title">
            <span data-volatile="">{greeting(now)}</span>
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="ga-page-header__description">
            <time dateTime={isoDay(now)}>{today}</time>
          </p>
        </div>
      </div>
      {brief.status === "error" ? <ErrorPanel title="Your brief could not be loaded" message={brief.message} onRetry={brief.reload} /> : null}
      {!brief.data && brief.status === "loading" ? <Skeleton label="Loading your brief" /> : null}
      {brief.data ? (
        <>
          {missing.length ? <p className="an-brief__quiet">{`${joinNames(missing)} could not be reached, so their items are not shown.`}</p> : null}
          <BriefFigures brief={brief.data} />
          <div className="an-brief__columns">
            <NeedsYou brief={brief.data} canStart={canStart} />
            <Position brief={brief.data} root={root} />
          </div>
        </>
      ) : null}
    </div>
  );
}
