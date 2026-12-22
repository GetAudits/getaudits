import { useEffect, useRef } from "react";

export type SealProps = {
  /** When the audit was submitted, already written in the location's time zone. */
  when?: string | null;
  auditorName: string;
  reportNo: string;
};

/** The words the seal says. It records an act and never certifies (constitution Article 8). */
export const SEAL_TITLE = "Submitted and recorded";

/**
 * The confirmation shown once, right after an audit is submitted (014, FR-014-09): an embossed
 * mark, "Submitted and recorded", the time in the location's time zone and who submitted it.
 * Focus moves to it so the result is read out; motion stops under reduced motion.
 */
export function Seal({ when, auditorName, reportNo }: SealProps) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    ref.current?.focus();
  }, []);
  return (
    <section ref={ref} className="ga-audits-seal" tabIndex={-1} aria-labelledby="ga-audits-seal-title">
      <svg className="ga-audits-seal__mark" width="72" height="72" viewBox="0 0 72 72" aria-hidden="true" focusable="false">
        <circle className="ga-audits-seal__rim" cx="36" cy="36" r="33" />
        <circle className="ga-audits-seal__ring" cx="36" cy="36" r="26" />
        <path className="ga-audits-seal__tick" d="M25 37l7 7 15-16" />
      </svg>
      <div className="ga-audits-seal__text">
        <h2 id="ga-audits-seal-title" className="ga-audits-seal__title">
          {SEAL_TITLE}
        </h2>
        <p className="ga-audits-seal__meta">
          {reportNo}
          {when ? ` · ${when}` : ""} · {auditorName}
        </p>
      </div>
    </section>
  );
}
