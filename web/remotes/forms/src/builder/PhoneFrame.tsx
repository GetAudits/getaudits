import type { ReactNode } from "react";

/** A phone-sized, scrollable frame for previewing how a form looks on the mobile app (moved from the
 * UI kit in 018, since only the builder preview uses it). */
export function PhoneFrame({ label, children }: { label: string; children?: ReactNode }) {
  return (
    <section className="ga-phone" aria-label={label}>
      <div className="ga-phone__screen">{children}</div>
    </section>
  );
}
