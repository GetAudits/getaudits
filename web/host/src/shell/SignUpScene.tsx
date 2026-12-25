import { Auditor, Colleague, Mark, MovingPicture } from "./MovingPicture";
import { WELCOME_SCENE } from "./sceneMotion";

/** The sign-up picture (021 FR-021-01): a colleague at a shop door waves someone in for its first audit. */
export function SignUpScene() {
  return (
    <MovingPicture
      className="ga-scene--welcome"
      scene={WELCOME_SCENE}
      viewBox="0 62 680 256"
      caption="Set up in the morning, walk your first site the same day."
    >
      <g transform="translate(0 300)">
        <path className="ga-scene__floor" d="M0 0H680" />
        {/* The shop: wall, window, door and awning. */}
        <g transform="translate(330 0)">
          <path className="ga-scene__plate" d="M0 0V-176H270V0z" />
          <path className="ga-scene__door" d="M182 0V-124H246V0z" />
          <path className="ga-scene__light" d="M192-112h44v58h-44z" opacity=".5" />
          <path className="ga-scene__light" d="M22-124H160v84H22z" opacity=".3" />
          <path className="ga-scene__crate" d="M34-40v-26h28v26zM118-40v-36h30v36z" />
          <path className="ga-scene__crate ga-scene__crate--two" d="M70-40v-20h38v20z" />
          <path className="ga-scene__awning" d="M-8-176H278L290-140H-20z" />
          <path className="ga-scene__stripe" d="M33-176h41l-4 36H22zM114-176h41v36h-44zM196-176h41l12 36h-48z" />
        </g>
        {/* A plant by the door. */}
        <g transform="translate(626 0)">
          <path className="ga-scene__leaf" d="M0-24q-22-10-18-36 18 6 18 30 0-30 14-42 10 28-14 48z" />
          <path className="ga-scene__carton" d="M-13-26h26L9 0H-9z" />
        </g>
        <Colleague />
        <Auditor />
      </g>
      <Mark part="mark-1" x={400} />
      <Mark part="mark-2" x={465} />
      <Mark part="mark-3" x={530} />
    </MovingPicture>
  );
}
