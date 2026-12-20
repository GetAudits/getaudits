/** The product name, written once so every screen spells it the same way. */
export const PRODUCT_NAME = "GetAudits";

/** The GetAudits symbol: a shield with a check mark (product owner, 20-12-2026). */
export function ShieldIcon({ size = 24 }: { size?: number }) {
  return (
    <svg
      className="ga-brand__shield"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M12 1.5 3.5 4.75v6.1c0 5.3 3.6 10.1 8.5 11.65 4.9-1.55 8.5-6.35 8.5-11.65v-6.1z" fill="currentColor" />
      <path
        d="m8 12.2 2.7 2.7L16.2 9.4"
        fill="none"
        stroke="var(--ga-color-on-primary, #fff)"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export type BrandMarkProps = { suffix?: string; size?: number };

/** Shield followed by "GetAudits", the mark shown on every screen. */
export function BrandMark({ suffix, size }: BrandMarkProps) {
  return (
    <span className="ga-brand">
      <ShieldIcon size={size} />
      <span className="ga-brand__name">{suffix ? `${PRODUCT_NAME} ${suffix}` : PRODUCT_NAME}</span>
    </span>
  );
}

/** The copyright line shown at the foot of every screen; the year is the current one. */
export function Copyright() {
  return (
    <p className="ga-copyright">
      {`\u00a9 ${new Date().getFullYear()} ${PRODUCT_NAME}. All rights reserved.`}
    </p>
  );
}
