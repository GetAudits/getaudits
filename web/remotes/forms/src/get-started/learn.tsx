import { EmptyState, PageHeader } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import { Link, useParams } from "react-router";

/**
 * Learn: short guides written for GetAudits (FR-008-08, plan A11). Static pages in this remote,
 * no service; links point at the screens each guide talks about.
 */
type Guide = { id: string; title: string; summary: string; steps: ReactNode[]; link: { to: string; label: string } };

export const GUIDES: Guide[] = [
  {
    id: "build-a-checklist",
    title: "Build a checklist",
    summary: "Make a checklist from a template or from scratch, then publish it so auditors can use it.",
    steps: [
      "Open Checklist builder and choose Start from scratch, or pick a template from the template library and use it.",
      "Add pages, sections and questions. Choice questions can carry a score, mark an answer as failed and ask for a photo or a comment.",
      "Use Preview to read it as an auditor will, then Publish. Later edits stay in a draft until you publish again.",
    ],
    link: { to: "/forms", label: "Open the checklist builder" },
  },
  {
    id: "schedule-audits",
    title: "Schedule audits",
    summary: "Plan audits so the right people get them on time.",
    steps: [
      "Open Schedules and choose New schedule.",
      "Pick the checklist, the location and who carries it out, then how often it repeats and when it is due.",
      "The people you assign see the audit in their list when it is due.",
    ],
    link: { to: "/schedules", label: "Open Schedules" },
  },
  {
    id: "run-an-audit",
    title: "Run an audit on a phone",
    summary: "Carry out an audit on site, with photos and comments.",
    steps: [
      "Sign in on your phone's browser and open Audits.",
      "Choose Start audit, pick the checklist and the location, and answer each question.",
      "Add a photo or a comment where a failed answer asks for one, then submit. The report is ready straight away.",
    ],
    link: { to: "/audits", label: "Open Audits" },
  },
  {
    id: "follow-up-actions",
    title: "Follow up actions",
    summary: "Turn failed answers into actions and see them through.",
    steps: [
      "Raise an action from a failed answer, or on its own, with an owner and a due date.",
      "The owner sees it under My actions, adds evidence and marks it done; they can ask for more time.",
      "Track open and overdue actions in Actions until every one is closed.",
    ],
    link: { to: "/actions", label: "Open Actions" },
  },
  {
    id: "reports-and-analytics",
    title: "Read reports and analytics",
    summary: "See the results of each audit and how scores change over time.",
    steps: [
      "Open a submitted audit to read its report: the score, the score by section and the failed answers.",
      "Open Insights to compare scores across locations, checklists and dates.",
      "Reports show results only; they never say that a site is compliant or certified.",
    ],
    link: { to: "/analytics", label: "Open Insights" },
  },
];

/** The Learn tab: one card per guide. */
export function LearnList({ guidePath }: { guidePath: (id: string) => string }) {
  return (
    <ul className="ga-forms-cards">
      {GUIDES.map((g) => (
        <li key={g.id}>
          <article className="ga-forms-card" aria-label={g.title}>
            <h2 className="ga-forms-card__title">
              <Link to={guidePath(g.id)}>{g.title}</Link>
            </h2>
            <p>{g.summary}</p>
          </article>
        </li>
      ))}
    </ul>
  );
}

/** Every guide on one page, at `get-started/learn` (023 plan A3). */
export function GuidesPage({ guidePath }: { guidePath: (id: string) => string }) {
  return (
    <>
      <PageHeader title="Guides" description="Five short reads that take you from a blank page to a finished audit." />
      <LearnList guidePath={guidePath} />
    </>
  );
}

/** One guide, at `get-started/learn/:guide`. */
export function GuidePage({ backPath }: { backPath: string }) {
  const g = GUIDES.find((x) => x.id === useParams().guide);
  const back = <Link data-back to={backPath}>Back to Learn</Link>;
  if (!g) return <EmptyState title="Guide not found" action={back} />;
  return (
    <>
      <p>{back}</p>
      <PageHeader title={g.title} description={g.summary} />
      <ol>
        {g.steps.map((s, i) => (
          <li key={i}>{s}</li>
        ))}
      </ol>
      <p>
        <Link to={g.link.to}>{g.link.label}</Link>
      </p>
    </>
  );
}
