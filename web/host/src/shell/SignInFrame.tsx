import { AuditStrip, BrandMark, Copyright } from "@getaudits/ui-kit";
import { useId, type ReactNode } from "react";
// Loaded with the sign-in pages, so it stays out of the host's first load (budget 184 KB).
import "./signIn.css";

/** The example the panel draws: one audit, 44 questions in four sections, three of them failed. */
const EXAMPLE = "ppppfppppppp.pppppfppppnppp.pppppfpppp.ppppnppp";

/**
 * The sign-in pages' frame (020, redrawn in 023): a navy panel with one large audit strip beside
 * the form, and a compact band above it on narrow screens. The page's own content goes in the form.
 */
export function SignInFrame({ lead, children }: { lead?: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <main className="ga-signin">
      <aside className="ga-signin__panel" aria-label="About GetAudits">
        <BrandMark size={32} />
        <div className="ga-signin__pitch">
          <p className="ga-signin__headline">Every answer, on the record.</p>
          <AuditStrip marks={EXAMPLE} size="lg" decorative />
          <p className="ga-signin__summary">
            One audit, 44 questions. The tall marks are the three that failed.
          </p>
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
