import { useEffect, useRef, useState, type ReactNode } from "react";
import { playScene } from "./sceneMotion";

/** Whether the person asked their device for less motion; unknown counts as no. */
const calm = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** One leg from the hip: thigh and shin turn on their own joints. */
function Leg({ name, className }: { name: string; className: string }) {
  return (
    <g data-part={`${name}-thigh`} className={`ga-scene__hip ${className}`}>
      <path d="M0-66V-34" />
      <g data-part={`${name}-shin`} className="ga-scene__knee">
        <path d="M0-34V-6" />
        <path className="ga-scene__shoe" d="M-6-6h9q9 1 10 6H-6z" />
      </g>
    </g>
  );
}

/** A person in profile, facing right, with their feet at 0,0. */
function Person({ name, vest, hair, front, children }: { name: string; vest: boolean; hair: ReactNode; front?: ReactNode; children: ReactNode }) {
  return (
    <g data-part={name} className={`ga-scene__${name}`}>
      <ellipse className="ga-scene__shadow" cx="2" cy="1" rx="26" ry="4" />
      <Leg name={`${name}-far`} className="ga-scene__leg ga-scene__leg--far" />
      <Leg name={`${name}-near`} className="ga-scene__leg" />
      <g data-part={`${name}-upper`} className="ga-scene__waist">
        <path className="ga-scene__skin" d="M-5-126h10v14H-5z" />
        <path className="ga-scene__shirt" d="M-14-102q0-14 14-14t14 14l1 40h-30z" />
        {vest ? (
          <>
            <path className="ga-scene__vest" d="M-15-98q1-17 11-18l4 16 5-16q9 2 10 18l1 34h-32z" />
            <path className="ga-scene__band" d="M-16-82h32v6h-32z" />
          </>
        ) : null}
        <circle className="ga-scene__skin" cx="2" cy="-136" r="15" />
        <path className="ga-scene__skin" d="M15-138l6 5-6 3z" />
        <circle className="ga-scene__ink" cx="10" cy="-139" r="1.6" />
        <path className="ga-scene__smile" d="M9-129q4 1 5-2" />
        {hair}
        {children}
      </g>
      {front}
    </g>
  );
}

function Mark({ part, x, failed = false }: { part: string; x: number; failed?: boolean }) {
  return (
    <g transform={`translate(${x} 84)`}>
      <g data-part={part} className={`ga-scene__mark${failed ? " ga-scene__mark--failed" : ""}`}>
        <path className="ga-scene__pin" d="M-7 14L0 26l7-12z" />
        <circle r="18" />
        {failed ? <path d="M0-9V3M0 8.5v.5" /> : <path d="M-8 0l5.5 6L8.5-6.5" />}
      </g>
    </g>
  );
}

/**
 * The sign-in picture (020 FR-020-07): someone walks a site with a tablet and checks each thing;
 * the fire exit is blocked, so a colleague clears it and the mark turns. It is a decoration, and
 * the caption says the same in words. Under reduced motion it stands still, finished.
 */
export function SignInScene({ caption }: { caption: string }) {
  const svg = useRef<SVGSVGElement>(null);
  const playing = useRef<Animation[]>([]);
  const [paused, setPaused] = useState(false);
  const [moves, setMoves] = useState(false);

  useEffect(() => {
    if (!svg.current || calm()) return;
    playing.current = playScene(svg.current);
    setMoves(playing.current.length > 0);
    return () => playing.current.forEach((a) => a.cancel());
  }, []);

  const toggle = () => {
    playing.current.forEach((a) => (paused ? a.play() : a.pause()));
    setPaused(!paused);
  };

  return (
    <div className="ga-scene">
      <svg ref={svg} className="ga-scene__art" viewBox="0 56 680 262" aria-hidden="true" focusable="false">
        <g transform="translate(0 300)">
          <path className="ga-scene__floor" d="M0 0H680" />

          {/* The extinguisher on the wall. */}
          <g transform="translate(168 0)">
            <path className="ga-scene__plate" d="M-24-150h48v108h-48z" />
            <path className="ga-scene__red" d="M-11-108q0-10 11-10t11 10v50h-22z" />
            <path className="ga-scene__light" d="M-11-92h22v14h-22z" />
            <path className="ga-scene__line" d="M0-118v-8M-9-126H9M9-126q12 6 8 26" />
          </g>

          {/* The shelf. */}
          <g transform="translate(296 0)">
            <path className="ga-scene__frame" d="M0 0V-150M96 0V-150M0-146H96M0-98H96M0-50H96M0-6H96" />
            <path className="ga-scene__crate" d="M8-98v-32h34v32zM8-50v-28h26v28zM58-6v-32h30V-6z" />
            <path className="ga-scene__crate ga-scene__crate--two" d="M50-98v-24h36v24zM42-50v-36h44v36zM10-6v-26h38V-6z" />
          </g>

          {/* The fire exit. */}
          <g transform="translate(488 0)">
            <path className="ga-scene__plate" d="M-6 0V-158H78V0z" />
            <path className="ga-scene__door" d="M2 0V-150H70V0z" />
            <path className="ga-scene__light" d="M12-138h48v44H12z" opacity=".5" />
            <path className="ga-scene__line" d="M10-68h52" />
            <path className="ga-scene__exit" d="M10-184h52v18H10z" />
            <path className="ga-scene__runner" d="M24-175h22m-6-5 6 5-6 5" />
          </g>

          <Person
            name="auditor"
            vest
            hair={<path className="ga-scene__hair" d="M-13-132q-5-22 14-23 16-1 17 12-8-3-14-2-3 8-9 9 1 9-3 14-7-2-5-10z" />}
          >
            {/* One arm holds the tablet, the other hand taps it. */}
            <path className="ga-scene__arm" d="M1-108L7-84 26-86" />
            <g transform="rotate(14 32 -92)">
              <rect className="ga-scene__tablet" x="27" y="-110" width="7" height="32" rx="2" />
            </g>
            <g data-part="auditor-hand" className="ga-scene__shoulder">
              <path className="ga-scene__arm" d="M-2-106L3-82 22-96" />
              <circle className="ga-scene__skin" cx="23" cy="-97" r="4.5" />
            </g>
          </Person>

          <Person
            name="colleague"
            vest={false}
            hair={
              <>
                <circle className="ga-scene__hair" cx="-13" cy="-146" r="7" />
                <path className="ga-scene__hair" d="M-13-130q-6-24 15-24 14 0 15 11-14 0-18 4-4 9-12 9z" />
              </>
            }
          >
            <g data-part="colleague-arms" className="ga-scene__shoulder">
              <path className="ga-scene__arm" d="M0-106L6-80 28-74" />
              <circle className="ga-scene__skin" cx="29" cy="-74" r="4.5" />
            </g>
          </Person>

          <g data-part="box" className="ga-scene__box">
            <path className="ga-scene__carton" d="M-20 0v-34h40V0z" />
            <path className="ga-scene__tape" d="M-4-34h8v13h-8z" />
          </g>
        </g>

        <Mark part="mark-1" x={168} />
        <Mark part="mark-2" x={344} />
        <Mark part="mark-3-failed" x={524} failed />
        <Mark part="mark-3" x={524} />
      </svg>
      <p className="ga-signin__summary">{caption}</p>
      {moves ? (
        <button type="button" className="ga-scene__pause" onClick={toggle}>
          {paused ? "Play animation" : "Pause animation"}
        </button>
      ) : null}
    </div>
  );
}
