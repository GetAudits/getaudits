import { Auditor, Colleague, Mark, MovingPicture } from "./MovingPicture";
import { SITE_SCENE } from "./sceneMotion";

/**
 * The sign-in picture (020 FR-020-07): someone walks a site with a tablet and checks each thing;
 * the fire exit is blocked, so a colleague clears it and the mark turns.
 */
export function SignInScene() {
  return (
    <MovingPicture
      scene={SITE_SCENE}
      viewBox="0 56 680 262"
      caption="Walk the site, check each thing, and see every problem through until it is fixed."
    >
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

        <Auditor />
        <Colleague />

        <g data-part="box" className="ga-scene__box">
          <path className="ga-scene__carton" d="M-20 0v-34h40V0z" />
          <path className="ga-scene__tape" d="M-4-34h8v13h-8z" />
        </g>
      </g>

      <Mark part="mark-1" x={168} />
      <Mark part="mark-2" x={344} />
      <Mark part="mark-3-failed" x={524} failed />
      <Mark part="mark-3" x={524} />
    </MovingPicture>
  );
}
