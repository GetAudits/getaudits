import { useEffect, useRef, useState, type ReactNode } from "react";
import { playScene, type Scene } from "./sceneMotion";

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

export function Mark({ part, x, failed = false }: { part: string; x: number; failed?: boolean }) {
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

/** Someone in a hi-vis vest with a tablet: one arm holds it, the other hand taps it. */
export function Auditor() {
  return (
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
  );
}

export function Colleague() {
  return (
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
  );
}

/**
 * A picture with moving people (020 FR-020-07, 021 FR-021-01). It is a decoration, and the caption
 * says the same in words. It can be paused; under reduced motion it stands still, finished.
 */
export function MovingPicture({ scene, viewBox, caption, className = "", children }: { scene: Scene; viewBox: string; caption: string; className?: string; children: ReactNode }) {
  const svg = useRef<SVGSVGElement>(null);
  const playing = useRef<Animation[]>([]);
  const [paused, setPaused] = useState(false);
  const [moves, setMoves] = useState(false);

  useEffect(() => {
    if (!svg.current || calm()) return;
    playing.current = playScene(svg.current, scene);
    setMoves(playing.current.length > 0);
    return () => playing.current.forEach((a) => a.cancel());
  }, [scene]);

  const toggle = () => {
    playing.current.forEach((a) => (paused ? a.play() : a.pause()));
    setPaused(!paused);
  };

  return (
    <div className={`ga-scene ${className}`}>
      <svg ref={svg} className="ga-scene__art" viewBox={viewBox} aria-hidden="true" focusable="false">
        {children}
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
