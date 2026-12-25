import { useCan } from "@getaudits/host-contract";
import { EmptyState, PageHeader } from "@getaudits/ui-kit";
import { ColumnChart } from "@getaudits/ui-parts/column-chart";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { overviewApiPlatformStaffOverviewGet } from "../api/generated/sdk.gen";
import type { StaffCustomerRow } from "../api/generated/types.gen";
import { STAFF } from "../features";
import { Figures } from "../shared/Figures";
import { Loaded } from "../shared/Loaded";
import { useResource } from "../shared/useResource";
import { day, Health } from "../shared/words";
import { PRIVACY } from "./privacy";

const seen = (c: StaffCustomerRow) => (c.lastActiveAt ? `Last used on ${day(c.lastActiveAt)}.` : "Nobody has used it yet.");

/** Why an organisation is on the list, in one line. */
export function reason(c: StaffCustomerRow): string {
  if (c.health === "payment") return `A payment failed.${c.expiresAt ? ` The plan runs to ${day(c.expiresAt)}.` : ""}`;
  if (c.trial && c.expiresAt) return `The trial ends on ${day(c.expiresAt)}. ${seen(c)}`;
  return seen(c);
}

export function minutes(value: number | null): string {
  if (value === null) return "None yet";
  if (value < 1) return "Under 1 min";
  if (value < 60) return `${value} min`;
  return value < 48 * 60 ? `${Math.round(value / 60)} h` : `${Math.round(value / 1440)} days`;
}

const month = (value: string, form: "long" | "short") => new Intl.DateTimeFormat("en-GB", { month: form, ...(form === "long" ? { year: "numeric" } : {}), timeZone: "UTC" }).format(new Date(`${value}-15T00:00:00Z`));

/** What needs a decision, then how the product is doing (027 FR-027-08). */
export function OverviewPage({ root }: { root: string }) {
  const client = usePlatformClient();
  const inbox = useCan(STAFF.help);
  const page = useResource((signal) => unwrap(overviewApiPlatformStaffOverviewGet({ client, signal })), "overview");
  return (
    <>
      <PageHeader title="Overview" description="What needs a decision, and how GetAudits is doing." />
      <Loaded from={page} what="the overview">
        {({ totals, help, lookAt, joined }) => (
          <>
            <section aria-labelledby="sp-look">
              <h2 id="sp-look" className="sp-heading">
                To look at
              </h2>
              {lookAt.length ? (
                <ul className="sp-rows">
                  {lookAt.map((c) => (
                    <li key={c.id}>
                      <div>
                        <Link to={`${root}customers/${c.id}`}>{c.name}</Link>
                        <span className="sp-sub">{reason(c)}</span>
                      </div>
                      <Health value={c.health} />
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState title="Nothing needs you today" description="No failed payments, trials ending this week or customers gone quiet." />
              )}
            </section>
            <Figures
              items={[
                { label: "Organisations", value: totals.organisations, note: `${totals.paying} paying, ${totals.trials} on trial` },
                { label: "Used this week", value: totals.activeThisWeek, note: "someone signed in" },
                { label: "Waiting for a first answer", value: help.unanswered, note: `of ${help.open} open` },
                { label: "Usual time to a first answer", value: minutes(help.firstAnswerMinutes), note: "last 30 days" },
              ]}
            />
            <div className="sp-halves">
              <section aria-labelledby="sp-joined">
                <h2 id="sp-joined" className="sp-heading">
                  Organisations that joined
                </h2>
                <ColumnChart title="Organisations that joined, by month" data={joined.map((m) => ({ label: month(m.month, "long"), short: month(m.month, "short"), value: m.count }))} emptyText="Nobody has joined in the last six months." />
              </section>
              <section aria-labelledby="sp-help">
                <h2 id="sp-help" className="sp-heading">
                  Support
                </h2>
                <dl className="ga-details">
                  <dt>Open requests</dt>
                  <dd>{help.open}</dd>
                  <dt>Closed in 7 days</dt>
                  <dd>{help.closedThisWeek}</dd>
                </dl>
                {inbox ? <Link to={`${root}inbox`}>Open the inbox</Link> : null}
              </section>
            </div>
            <p className="ga-hint">{PRIVACY}</p>
          </>
        )}
      </Loaded>
    </>
  );
}
