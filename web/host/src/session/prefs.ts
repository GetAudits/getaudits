/**
 * Device preferences of one user (014 plan A5): kept in local storage under `ga:prefs:<user id>`,
 * nothing else about the user. T14 adds theme and density to the same record.
 */
export type Prefs = { menuCollapsed?: boolean };

const key = (userId: string) => `ga:prefs:${userId}`;

/** What is stored for the user; unknown or malformed values are dropped. */
export function readPrefs(userId: string): Prefs {
  let raw: unknown;
  try {
    raw = JSON.parse(localStorage.getItem(key(userId)) ?? "{}");
  } catch {
    return {};
  }
  const prefs: Prefs = {};
  if (raw && typeof raw === "object" && typeof (raw as Prefs).menuCollapsed === "boolean") {
    prefs.menuCollapsed = (raw as Prefs).menuCollapsed;
  }
  return prefs;
}

export function writePrefs(userId: string, change: Prefs): void {
  try {
    localStorage.setItem(key(userId), JSON.stringify({ ...readPrefs(userId), ...change }));
  } catch {
    // Storage full or blocked: the choice lasts for this page only.
  }
}
