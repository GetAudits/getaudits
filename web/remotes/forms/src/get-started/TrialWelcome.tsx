import { useHost, type ApiClient } from "@getaudits/host-contract";
import { useEffect, useState } from "react";
import { Link } from "react-router";

// 022 T4 (FR-022-04; AC-022-03): on a free trial, Get started opens with the days left and four
// steps, each done once its data exists in the account.

type Done = { checklist: boolean; team: boolean; audit: boolean };
const NONE: Done = { checklist: false, team: false, audit: false };
const DAY = 86_400_000;

/** How many records a list has; 0 when this person may not read it. */
async function total(apiClient: ApiClient, path: string): Promise<number> {
  try {
    const res = await apiClient.fetch(path, { method: "GET" });
    return res.ok ? (((await res.json()) as { total?: number }).total ?? 0) : 0;
  } catch {
    return 0;
  }
}

export function TrialWelcome() {
  const { session, apiClient } = useHost();
  const billing = session.billing;
  const ends = billing?.trial && billing.expiresAt ? Date.parse(billing.expiresAt) : null;
  const [now] = useState(() => Date.now());
  const [done, setDone] = useState<Done>(NONE);

  useEffect(() => {
    if (ends === null) return;
    let live = true;
    void Promise.all([
      total(apiClient, "/api/forms/checklists?status=published&page=1&size=1"),
      total(apiClient, "/api/platform/users?page=1&size=1"),
      total(apiClient, "/api/audits/audits?status=submitted&page=1&size=1"),
    ]).then(([checklists, users, audits]) => {
      if (live) setDone({ checklist: checklists > 0, team: users > 1, audit: audits > 0 });
    });
    return () => {
      live = false;
    };
  }, [apiClient, ends]);

  if (ends === null) return null;
  const left = Math.ceil((ends - now) / DAY);
  const title = left > 0 ? `Your free trial: ${left} ${left === 1 ? "day" : "days"} left` : "Your free trial has ended";
  const steps = [
    { to: "?tab=template", label: "Pick a template or build a checklist", done: done.checklist },
    { to: "/configuration/users", label: "Invite your team", done: done.team },
    { to: "/audits/start", label: "Run your first audit", done: done.audit },
    { to: "/audits", label: "See your report", done: done.audit },
  ];
  return (
    <section className="ga-forms-trial" aria-labelledby="ga-forms-trial">
      <div>
        <h2 id="ga-forms-trial">{title}</h2>
        <p>
          {left > 0 ? "Try every feature. These four steps take you from a checklist to a finished report." : "Everything you made is still here to read. Choose a plan to keep working."}
        </p>
        {session.owner ? <Link to="/configuration/billing">See the plans</Link> : null}
      </div>
      <ol className="ga-forms-next">
        {steps.map((s) => (
          <li key={s.label} data-done={s.done || undefined}>
            <Link to={s.to}>{s.label}</Link>
            {s.done ? <span className="ga-forms-trial__done">Done</span> : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
