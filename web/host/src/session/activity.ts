/**
 * When this browser was last used, shared by its tabs through local storage: the idle sign-out
 * reads it, and a page opened again after too long starts signed out. It holds a time and the
 * organisation's limit, nothing about the person.
 */
export const ACTIVITY_KEY = "ga.activity";
/** Set when the idle limit ended the session, so the sign-in page can say why. */
export const IDLE_NOTICE_KEY = "ga.idle";
export const IDLE_MINUTES = 15;

type Activity = { at: number; minutes: number };

export function readActivity(): Activity | null {
  try {
    const held = JSON.parse(localStorage.getItem(ACTIVITY_KEY) ?? "null") as Activity | null;
    return held && held.at > 0 && held.minutes > 0 ? held : null;
  } catch {
    return null;
  }
}

export function markActive(minutes: number): void {
  localStorage.setItem(ACTIVITY_KEY, JSON.stringify({ at: Date.now(), minutes }));
}

/** A completed sign-in is activity: a record left from an earlier session must not end this one. */
export function startActivity(): void {
  markActive(readActivity()?.minutes ?? IDLE_MINUTES);
}

/** Milliseconds left before the idle limit; 0 or less when it has passed. */
export function idleLeft(held: Activity): number {
  return held.at + held.minutes * 60_000 - Date.now();
}
