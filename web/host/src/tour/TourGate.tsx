import { lazy, Suspense, useEffect, useState } from "react";
import { readPrefs, writePrefs } from "../session/prefs";

/** The tour's steps, texts and styles load only when one is about to run. */
const Tour = lazy(() => import("./Tour"));

/** Asks for the tour of the screen that is open, whoever has seen it. */
export const TOUR_EVENT = "ga:tour";

/** Ids in a page's address say which record is open, not which screen it is. */
export function screenOf(pathname: string): string {
  return pathname.replace(/\/+$/, "").replace(/\/[0-9a-f]{32}(?=\/|$)/g, "/:id") || "/";
}

/** A script driving the browser has no use for a tour, and it would cover what the script needs. */
const automated = () => navigator.webdriver === true;

/** Shows a short tour the first time a person opens a screen, and again when they ask (030). */
export function TourGate({ userId, pathname }: { userId: string; pathname: string }) {
  const screen = screenOf(pathname);
  const [run, setRun] = useState<{ screen: string; asked: boolean } | null>(null);

  useEffect(() => {
    const prefs = readPrefs(userId);
    const due = !prefs.toursOff && !prefs.toursSeen?.includes(screen) && !automated();
    setRun(due ? { screen, asked: false } : null);
    const ask = () => setRun({ screen, asked: true });
    window.addEventListener(TOUR_EVENT, ask);
    return () => window.removeEventListener(TOUR_EVENT, ask);
  }, [userId, screen]);

  if (run?.screen !== screen) return null;
  const { asked } = run;
  return (
    <Suspense fallback={null}>
      <Tour
        key={`${screen}${asked}`}
        screen={screen}
        asked={asked}
        welcome={!readPrefs(userId).toursSeen?.length}
        onEnd={(result) => {
          setRun(null);
          if (result === "missed") return;
          const seen = readPrefs(userId).toursSeen ?? [];
          writePrefs(userId, { toursSeen: [...new Set([...seen, screen])], ...(result === "off" ? { toursOff: true } : {}) });
        }}
      />
    </Suspense>
  );
}
