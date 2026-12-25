import type { Density, ThemeChoice } from "@getaudits/ui-kit";

/**
 * Device preferences of one user (014 plan A5): kept in local storage under `ga:prefs:<user id>`,
 * nothing else about the user: menu collapse, theme, density, the announcements they closed
 * and the screen tours they have seen (030).
 */
export type Prefs = { menuCollapsed?: boolean; theme?: ThemeChoice; density?: Density; closedNews?: string[]; toursSeen?: string[]; toursOff?: boolean };

const key = (userId: string) => `ga:prefs:${userId}`;
const THEMES: readonly ThemeChoice[] = ["light", "dark", "system"];
const DENSITIES: readonly Density[] = ["comfortable", "compact"];

/** What is stored for the user; unknown or malformed values are dropped. */
export function readPrefs(userId: string): Prefs {
  let raw: unknown;
  try {
    raw = JSON.parse(localStorage.getItem(key(userId)) ?? "{}");
  } catch {
    return {};
  }
  const prefs: Prefs = {};
  if (!raw || typeof raw !== "object") return prefs;
  const r = raw as Record<string, unknown>;
  if (typeof r.menuCollapsed === "boolean") prefs.menuCollapsed = r.menuCollapsed;
  if (THEMES.includes(r.theme as ThemeChoice)) prefs.theme = r.theme as ThemeChoice;
  if (DENSITIES.includes(r.density as Density)) prefs.density = r.density as Density;
  if (Array.isArray(r.closedNews)) prefs.closedNews = r.closedNews.filter((id) => typeof id === "string");
  if (Array.isArray(r.toursSeen)) prefs.toursSeen = r.toursSeen.filter((id) => typeof id === "string");
  if (typeof r.toursOff === "boolean") prefs.toursOff = r.toursOff;
  return prefs;
}

export function writePrefs(userId: string, change: Prefs): void {
  try {
    localStorage.setItem(key(userId), JSON.stringify({ ...readPrefs(userId), ...change }));
  } catch {
    // Storage full or blocked: the choice lasts for this page only.
  }
}
