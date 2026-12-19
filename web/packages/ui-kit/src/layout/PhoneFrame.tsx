import type { ReactNode } from "react";
import { cx } from "../util";

export type PhoneFrameProps = {
  /** Accessible name of the preview region, for example "Phone preview". */
  label: string;
  children?: ReactNode;
  className?: string;
};

/** A phone-sized, scrollable frame for previewing how a form looks on the mobile app. */
export function PhoneFrame({ label, children, className }: PhoneFrameProps) {
  return (
    <section className={cx("ga-phone", className)} aria-label={label}>
      <div className="ga-phone__screen">{children}</div>
    </section>
  );
}
