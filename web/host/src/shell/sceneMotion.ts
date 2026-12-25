/**
 * How the people on the sign-in and sign-up pages move (020 FR-020-07, 021 FR-021-01). The browser's own animation interface
 * plays it, so it can be paused and there is nothing to download. All times are parts of one loop.
 */
export const LOOP_MS = 17_000;
/** Time for one step; the legs swing at this pace however far the walk is. */
const STEP_MS = 420;

type Frame = Keyframe & { offset: number };
type Walk = [from: number, to: number];

/** The auditor's three walks: to the extinguisher, to the shelf, to the door. */
export const AUDITOR_WALKS: Walk[] = [[0, 0.1], [0.23, 0.33], [0.46, 0.56]];
/** The colleague walks in to the box, then out with it. */
export const COLLEAGUE_WALKS: Walk[] = [[0.6, 0.7], [0.78, 0.9]];

/** Swings a limb between `a` and `b` degrees on every step of each walk, and rests at `rest`. */
export function swing(walks: Walk[], a: number, b: number, rest = 0, lift = 0, loop = LOOP_MS): Frame[] {
  const frames: Frame[] = [{ offset: 0, transform: `rotate(${rest}deg)` }];
  for (const [from, to] of walks) {
    const steps = Math.max(2, Math.round(((to - from) * loop) / STEP_MS));
    if (from > 0) frames.push({ offset: from, transform: `rotate(${rest}deg)` });
    for (let i = 1; i < steps; i += 1) {
      const at = (n: number) => from + ((to - from) * n) / steps;
      // Half way through a step the lifted shin is bent most.
      if (lift && i % 2) frames.push({ offset: at(i - 0.5), transform: `rotate(${lift}deg)` });
      frames.push({ offset: at(i), transform: `rotate(${i % 2 ? a : b}deg)` });
    }
    frames.push({ offset: to, transform: `rotate(${rest}deg)` });
  }
  frames.push({ offset: 1, transform: `rotate(${rest}deg)` });
  return frames;
}

const at = (offset: number, transform: string, opacity?: number): Frame => ({ offset, transform, ...(opacity === undefined ? {} : { opacity }) });
/** A mark that springs up beside what was checked, and stays until the loop ends. */
const pop = (when: number, until = 0.97): Frame[] => [
  at(0, "scale(0)", 0),
  at(when, "scale(0)", 0),
  at(when + 0.015, "scale(1.18)", 1),
  at(when + 0.025, "scale(1)", 1),
  at(until, "scale(1)", 1),
  at(Math.min(until + 0.02, 1), "scale(0)", 0),
  ...(until + 0.02 < 1 ? [at(1, "scale(0)", 0)] : []),
];
const tap = (moments: number[]): Frame[] => [
  at(0, "rotate(0deg)"),
  ...moments.flatMap((m) => [at(m - 0.02, "rotate(0deg)"), at(m - 0.008, "rotate(-16deg)"), at(m, "rotate(0deg)")]),
  at(1, "rotate(0deg)"),
];

/** Each moving part, by its `data-part`, and its path through the loop. */
export const PARTS: Record<string, Frame[]> = {
  auditor: [at(0, "translate(-60px, 0)"), at(0.1, "translate(112px, 0)"), at(0.23, "translate(112px, 0)"), at(0.33, "translate(258px, 0)"), at(0.46, "translate(258px, 0)"), at(0.56, "translate(424px, 0)"), at(0.96, "translate(424px, 0)", 1), at(0.985, "translate(424px, 0)", 0), at(1, "translate(-60px, 0)", 0)],
  "auditor-near-thigh": swing(AUDITOR_WALKS, -26, 24),
  "auditor-near-shin": swing(AUDITOR_WALKS, 4, 14, 0, 46),
  "auditor-far-thigh": swing(AUDITOR_WALKS, 24, -26),
  "auditor-far-shin": swing(AUDITOR_WALKS, 14, 4, 0, 22),
  "auditor-hand": tap([0.17, 0.4, 0.6]),
  colleague: [at(0, "translate(740px, 0) scaleX(-1)"), at(0.6, "translate(740px, 0) scaleX(-1)"), at(0.7, "translate(578px, 0) scaleX(-1)"), at(0.765, "translate(578px, 0) scaleX(-1)"), at(0.78, "translate(578px, 0) scaleX(1)"), at(0.9, "translate(760px, 0) scaleX(1)"), at(1, "translate(760px, 0) scaleX(1)")],
  "colleague-near-thigh": swing(COLLEAGUE_WALKS, -26, 24),
  "colleague-near-shin": swing(COLLEAGUE_WALKS, 4, 14, 0, 46),
  "colleague-far-thigh": swing(COLLEAGUE_WALKS, 24, -26),
  "colleague-far-shin": swing(COLLEAGUE_WALKS, 14, 4, 0, 22),
  // Bends to the box, then stands with it.
  "colleague-upper": [at(0, "rotate(0deg)"), at(0.7, "rotate(0deg)"), at(0.725, "rotate(66deg)"), at(0.735, "rotate(66deg)"), at(0.76, "rotate(0deg)"), at(1, "rotate(0deg)")],
  "colleague-arms": [at(0, "rotate(38deg)"), at(0.7, "rotate(38deg)"), at(0.725, "rotate(-45deg)"), at(0.735, "rotate(-45deg)"), at(0.76, "rotate(0deg)"), at(1, "rotate(0deg)")],
  box: [at(0, "translate(524px, 0)"), at(0.735, "translate(524px, 0)"), at(0.76, "translate(540px, -66px)"), at(0.765, "translate(540px, -66px)"), at(0.78, "translate(616px, -66px)"), at(0.9, "translate(798px, -66px)", 1), at(0.91, "translate(798px, 0)", 0), at(0.985, "translate(524px, 0)", 0), at(1, "translate(524px, 0)", 1)],
  "mark-1": pop(0.17),
  "mark-2": pop(0.4),
  "mark-3-failed": pop(0.6, 0.84),
  "mark-3": pop(0.88),
};

export type Scene = { parts: Record<string, Frame[]>; ms: number };
export const SITE_SCENE: Scene = { parts: PARTS, ms: LOOP_MS };

/** Sign-up: the auditor walks up to the shop, a colleague waves, and the first checks are ticked. */
const WELCOME_MS = 12_000;
const ARRIVES: Walk[] = [[0, 0.25]];
const walk = (a: number, b: number, lift = 0) => swing(ARRIVES, a, b, 0, lift, WELCOME_MS);
export const WELCOME_SCENE: Scene = {
  ms: WELCOME_MS,
  parts: {
    auditor: [at(0, "translate(-60px, 0)"), at(0.25, "translate(236px, 0)"), at(0.95, "translate(236px, 0)", 1), at(0.98, "translate(236px, 0)", 0), at(1, "translate(-60px, 0)", 0)],
    "auditor-near-thigh": walk(-26, 24),
    "auditor-near-shin": walk(4, 14, 46),
    "auditor-far-thigh": walk(24, -26),
    "auditor-far-shin": walk(14, 4, 22),
    "auditor-hand": tap([0.46, 0.58, 0.7]),
    "colleague-arms": [
      at(0, "rotate(38deg)"),
      at(0.1, "rotate(38deg)"),
      ...[0.13, 0.16, 0.19, 0.22, 0.25, 0.28].map((when, i) => at(when, `rotate(${i % 2 ? -88 : -112}deg)`)),
      at(0.33, "rotate(38deg)"),
      at(1, "rotate(38deg)"),
    ],
    "mark-1": pop(0.46, 0.95),
    "mark-2": pop(0.58, 0.95),
    "mark-3": pop(0.7, 0.95),
  },
};

/** Plays a scene; the returned animations pause, play and stop together. */
export function playScene(root: Element, { parts, ms }: Scene): Animation[] {
  return Object.entries(parts).flatMap(([part, frames]) => {
    const el = root.querySelector(`[data-part="${part}"]`);
    return el?.animate ? [el.animate(frames, { duration: ms, iterations: Infinity })] : [];
  });
}
