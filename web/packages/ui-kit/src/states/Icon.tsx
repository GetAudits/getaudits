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

/**
 * Side menu and shell icons (014 T5). Kept apart from the department set above, so the
 * department icon picker does not offer them.
 */
const MENU_PATHS: Record<string, string> = {
  clipboard: "M9 3h6v3H9zM9 5H6v16h12V5h-3M9 14l2 2 4-4",
  calendar: "M4 6h16v15H4zM4 10h16M8 3v4M16 3v4",
  "check-circle": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6",
  image: "M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 6M15 9a1.5 1.5 0 1 0 0-.01",
  bell: "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
  settings: "M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1M15 4v4M9 10v4M17 16v4",
  form: "M5 3h14v18H5zM8 8h8M8 12h8M8 16h5",
  workflow: "M4 4h6v6H4zM14 14h6v6h-6zM7 10v4a3 3 0 0 0 3 3h4",
  chart: "M4 20V11M10 20V4M16 20v-7M2 20h20",
  report: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h7",
  sparkle: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z",
  grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  // The areas of the menu (023).
  today: "M4 6h16M4 12h10M4 18h6",
  flag: "M5 21V4h13l-3 4.5 3 4.5H5",
  list: "M9 6h11M9 12h11M9 18h11M4 6h1M4 12h1M4 18h1",
  users: "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2 20c0-4 3-6 7-6s7 2 7 6M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14.5c2.5.8 4 2.5 4 5.5",
  menu: "M4 6h16M4 12h16M4 18h16",
  "panel-left": "M3 4h18v16H3zM9 4v16",
  // The header's Go to, drawn as a search field (016 T2).
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5",
};

export const MENU_ICON_NAMES = Object.keys(MENU_PATHS);

export type IconProps = {
  name: string;
  /** Accessible name; leave out when the icon sits next to text that says the same. */
  label?: string;
  size?: number;
};

export function Icon({ name, label, size = 20 }: IconProps) {
  const d = PATHS[name] ?? MENU_PATHS[name] ?? PATHS.building!;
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
