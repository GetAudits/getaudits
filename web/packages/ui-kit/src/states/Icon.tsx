/**
 * Built-in line icons (24 by 24, drawn with currentColor). The keys match the platform service's
 * department icon set (plan A2 of feature 002).
 */
const PATHS: Record<string, string> = {
  building: "M4 21V4h10v17M14 9h6v12M7 8h2M7 12h2M7 16h2M17 13h1M17 17h1M2 21h20",
  factory: "M2 21V10l6 4V10l6 4V6h4l2 15zM6 18h2M11 18h2M16 18h2M2 21h20",
  store: "M3 9l2-5h14l2 5M3 9h18v2a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0zM5 13v8h14v-8M10 21v-5h4v5",
  warehouse: "M2 21V8l10-5 10 5v13M6 21v-9h12v9M6 15h12M6 18h12",
  kitchen: "M6 3v7a2 2 0 0 0 4 0V3M8 10v11M16 3c-2 0-3 3-3 6s1 4 3 4v8M16 3v18",
  office: "M3 21V7h7V3h11v18M7 11h1M7 15h1M14 7h1M18 7h1M14 11h1M18 11h1M14 15h1M18 15h1M2 21h20",
  truck: "M2 6h12v10H2zM14 10h4l3 3v3h-7M6 19a2 2 0 1 0 0-.01M17 19a2 2 0 1 0 0-.01",
  hospital: "M4 21V5h16v16M12 8v6M9 11h6M10 21v-4h4v4M2 21h20",
  school: "M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5M22 9v6",
  hotel: "M3 20V5M3 13h18v7M21 13a4 4 0 0 0-4-4h-7v4M7 11a1.5 1.5 0 1 0 0-.01",
  tools: "M14 6a4 4 0 0 0 5 5l-9 9a2 2 0 0 1-3-3l9-9a4 4 0 0 0-2-2M4 4l5 5M3 7l4-4",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4",
};

export const ICON_NAMES = Object.keys(PATHS);

export type IconProps = {
  name: string;
  /** Accessible name; leave out when the icon sits next to text that says the same. */
  label?: string;
  size?: number;
};

export function Icon({ name, label, size = 20 }: IconProps) {
  const d = PATHS[name] ?? PATHS.building!;
  return (
    <svg
      className="ga-icon"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      <path d={d} />
    </svg>
  );
}
