import { BrandMark, Copyright, Icon } from "@getaudits/ui-kit";
import { useId, type CSSProperties, type ReactNode } from "react";
// Loaded with the sign-in pages, so it stays out of the host's first load (budget 184 KB).
import "./signIn.css";

/** What GetAudits does, in plain words (020 FR-020-02): features that exist, no claims. */
const POINTS = [
  { icon: "clipboard", title: "Run audits on any device", text: "Checklists work on a phone on site, and answers wait to save when the signal drops." },
  { icon: "shield", title: "Act on what fails", text: "A failed answer can raise an action, set its priority and due date, and tell the right people." },
  { icon: "chart", title: "See every site at a glance", text: "Scores and trends by location, checklist and period." },
  { icon: "calendar", title: "Never miss a round", text: "Schedules plan who audits where and when, and flag what was missed." },
  { icon: "report", title: "Reports ready to share", text: "Each submitted audit becomes a report and a PDF, sent to the people you choose." },
  { icon: "form", title: "Build checklists your way", text: "Questions, scoring, conditions, pictures and tags in one builder." },
] as const;

/** The decorative example audit: rows tick in one by one; the last fails and raises an action. */
const EXAMPLE_ROWS = [
  { text: "Floors clean and dry", failed: false },
  { text: "Fridge at 5 \u00b0C or below", failed: false },
  { text: "Fire exit clear", failed: true },
] as const;

/** An illustration, hidden from screen readers: the words around it say what it shows. */
function ExampleAudit() {
  return (
    <div className="ga-signin__example" aria-hidden="true">
      <div className="ga-signin__example-head">
        <span className="ga-signin__example-tag">Example audit</span>
        <span className="ga-signin__example-title">Kitchen hygiene</span>
      </div>
      <div className="ga-signin__example-body">
        <ol className="ga-signin__example-rows">
          {EXAMPLE_ROWS.map((row, i) => (
            <li
              key={row.text}
              className={row.failed ? "ga-signin__example-row is-failed" : "ga-signin__example-row"}
              style={{ "--ga-signin-i": i } as CSSProperties}
            >
              <span className="ga-signin__example-mark">{row.failed ? "\u2715" : "\u2713"}</span>
              <span>{row.text}</span>
              {row.failed ? <span className="ga-signin__example-action">Action raised</span> : null}
            </li>
          ))}
        </ol>
        <svg className="ga-signin__example-ring" viewBox="0 0 48 48" width="72" height="72">
          <circle className="ga-signin__example-track" cx="24" cy="24" r="20" />
          <circle className="ga-signin__example-fill" cx="24" cy="24" r="20" pathLength="100" />
          <text x="24" y="28" textAnchor="middle">67%</text>
        </svg>
      </div>
    </div>
  );
}

/** How a checklist becomes action, in three steps. */
const STEPS = ["Build a checklist", "Run it on site", "Act and report"] as const;

/**
 * The sign-in pages' frame (020): a navy brand panel beside the form on a raised card, and a
 * compact band above the card on narrow screens. The page's own content goes in the card.
 */
export function SignInFrame({ lead, children }: { lead?: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <main className="ga-signin">
      <aside className="ga-signin__panel" aria-label="About GetAudits">
        <BrandMark size={32} />
        <div className="ga-signin__pitch">
          <p className="ga-signin__headline">Every audit, on record.</p>
          <p className="ga-signin__summary">
            Run checklists on site, act on what fails and see how every location is doing.
          </p>
          <ExampleAudit />
          <ul className="ga-signin__points">
            {POINTS.map((p, i) => (
              <li key={p.title} className="ga-signin__point" style={{ "--ga-signin-i": i } as CSSProperties}>
                <span className="ga-signin__point-icon" aria-hidden="true">
                  <Icon name={p.icon} size={20} />
                </span>
                <span>
                  <strong>{p.title}</strong>
                  <span className="ga-signin__point-text">{p.text}</span>
                </span>
              </li>
            ))}
          </ul>
          <div className="ga-signin__steps">
            <p className="ga-signin__steps-title">How it works</p>
            <ol className="ga-signin__steps-list">
              {STEPS.map((step, i) => (
                <li key={step} className="ga-signin__step" style={{ "--ga-signin-i": i } as CSSProperties}>
                  <span className="ga-signin__step-number" aria-hidden="true">
                    {i + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </aside>
      <div className="ga-signin__side">
        <section className="ga-signin__card" aria-labelledby={headingId}>
          <h1 id={headingId}>Sign in to GetAudits</h1>
          {lead ? <p className="ga-signin__lead">{lead}</p> : null}
          <div className="ga-signin__body">{children}</div>
        </section>
        <Copyright />
      </div>
    </main>
  );
}
