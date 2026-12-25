import { Button } from "@getaudits/ui-kit";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { stepsFor, type Step } from "./steps";
import "./tour.css";

/** How the tour ended: seen, not wanted on any screen, or the screen was not ready in time. */
export type TourResult = "seen" | "off" | "missed";

type Place = { left: number; top: number; width: number; height: number; /** The height of the card. */ card: number };

const LOOK_EVERY = 250;
/** A screen that is still loading after this keeps its tour for the next visit. */
const GIVE_UP = 12_000;
const EDGE = 8;
const CARD = 352;

/** The screen has its heading, nothing is loading, and no dialog is open. */
export function ready(doc: Document = document): boolean {
  const main = doc.getElementById("ga-main");
  return Boolean(main?.querySelector("h1")) && !main!.querySelector(".ga-skeleton, [aria-busy='true']") && !doc.querySelector("dialog[open], [role=dialog]");
}

/** Points at one part of the screen at a time, with Back, Next and two ways out (030). */
export default function Tour({ screen, asked, welcome, onEnd }: { screen: string; asked: boolean; welcome: boolean; onEnd: (result: TourResult) => void }) {
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [at, setAt] = useState(0);
  const [place, setPlace] = useState<Place | null>(null);
  const card = useRef<HTMLDivElement>(null);
  const before = useRef<Element | null>(null);
  const end = useRef(onEnd);
  end.current = onEnd;

  // Wait until the screen has settled: ready twice in a row with the same parts.
  useEffect(() => {
    let last = -1;
    let waited = 0;
    const timer = setInterval(() => {
      waited += LOOK_EVERY;
      const found = ready() ? stepsFor(screen, welcome) : [];
      if (found.length && found.length === last) {
        clearInterval(timer);
        before.current = document.activeElement;
        setSteps(found);
      } else if (waited >= GIVE_UP) {
        clearInterval(timer);
        end.current("missed");
      }
      last = found.length || -1;
    }, LOOK_EVERY);
    return () => clearInterval(timer);
  }, [screen, welcome]);

  const step = steps?.[at];

  const measure = useCallback(() => {
    if (!step) return;
    if (!step.target.isConnected) {
      // The screen changed under the tour: this stop is over, and the next one still there follows.
      const next = steps!.findIndex((s, i) => i > at && s.target.isConnected);
      if (next < 0) end.current("seen");
      else setAt(next);
      return;
    }
    const r = step.target.getBoundingClientRect();
    setPlace({ left: r.left, top: r.top, width: r.width, height: r.height, card: card.current?.offsetHeight || 260 });
  }, [step, steps, at]);

  useLayoutEffect(() => {
    if (!step) return;
    step.target.scrollIntoView?.({ block: step.target.getBoundingClientRect().height > window.innerHeight * 0.5 ? "start" : "center", inline: "nearest" });
    measure();
    card.current?.focus({ preventScroll: true });
    window.addEventListener("resize", measure);
    // Scrolling happens inside the frame, so it is heard on the way down.
    window.addEventListener("scroll", measure, true);
    return () => {
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [step, measure]);

  if (!steps || !step) return null;

  const finish = (result: TourResult) => {
    const back = before.current;
    onEnd(result);
    if (back instanceof HTMLElement && back.isConnected && back !== document.body) back.focus();
    else document.getElementById("ga-main")?.focus({ preventScroll: true });
  };
  const last = at === steps.length - 1;
  const below = place ? place.top + place.height / 2 < window.innerHeight / 2 : true;
  // Under the part or above it, wherever there is more room, and never off the screen.
  const style = place
    ? {
        left: Math.max(EDGE, Math.min(place.left, window.innerWidth - CARD - EDGE)),
        ...(below
          ? { top: Math.max(EDGE, Math.min(place.top + place.height + 14, window.innerHeight - place.card - EDGE)) }
          : { bottom: Math.max(EDGE, Math.min(window.innerHeight - place.top + 14, window.innerHeight - place.card - EDGE)) }),
      }
    : undefined;

  return (
    <div className="ga-tour">
      <div
        className="ga-tour__light"
        aria-hidden="true"
        style={place ? { left: place.left - EDGE, top: place.top - EDGE, width: place.width + EDGE * 2, height: place.height + EDGE * 2 } : undefined}
      />
      <div
        ref={card}
        className="ga-tour__card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="ga-tour-title"
        aria-describedby="ga-tour-text"
        tabIndex={-1}
        style={style}
        data-above={below || undefined}
        onKeyDown={(e) => {
          if (e.key === "Escape") finish("seen");
          if (e.key !== "Tab") return;
          const stops = [...card.current!.querySelectorAll<HTMLElement>("button")];
          const edge = e.shiftKey ? stops[0] : stops.at(-1);
          if (document.activeElement !== edge && !(e.shiftKey && document.activeElement === card.current)) return;
          e.preventDefault();
          (e.shiftKey ? stops.at(-1) : stops[0])?.focus();
        }}
      >
        <div className="ga-tour__top">
          <p className="ga-tour__count">
            {at + 1} of {steps.length}
          </p>
          <button type="button" className="ga-tour__close" aria-label="Close the tour" onClick={() => finish("seen")}>
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <h2 id="ga-tour-title">{step.title}</h2>
        <p id="ga-tour-text">{step.text}</p>
        <div className="ga-tour__buttons">
          {last ? null : (
            <Button size="sm" variant="ghost" onClick={() => finish("seen")}>
              Skip
            </Button>
          )}
          <span className="ga-tour__gap" />
          {at > 0 ? (
            <Button size="sm" onClick={() => setAt(at - 1)}>
              Back
            </Button>
          ) : null}
          <Button size="sm" variant="primary" onClick={() => (last ? finish("seen") : setAt(at + 1))}>
            {last ? "Done" : "Next"}
          </Button>
        </div>
        {asked ? null : (
          <button type="button" className="ga-tour__off" onClick={() => finish("off")}>
            Do not show tours on other screens
          </button>
        )}
      </div>
    </div>
  );
}
