import { cx } from "./util";
import "./stepper.css";

export type StepperProps = {
  steps: string[];
  /** Index of the current step. */
  current: number;
  /** Called with a done step's index; steps after the current one cannot be jumped to. */
  onSelect?: (index: number) => void;
  label?: string;
};

/** Progress through a fixed sequence of steps (FR-002-22). */
export function Stepper({ steps, current, onSelect, label = "Steps" }: StepperProps) {
  return (
    // Phones draw `data-now` above the bars, where the names have no room (029).
    <nav className="ga-steps" aria-label={label} data-now={`Step ${current + 1} of ${steps.length}: ${steps[current] ?? ""}`}>
      <ol className="ga-stepper">
        {steps.map((step, index) => {
          const state = index < current ? "done" : index === current ? "current" : "todo";
          return (
            <li
              key={step}
              className={cx("ga-stepper__step", `ga-stepper__step--${state}`)}
              aria-current={state === "current" ? "step" : undefined}
            >
              <span className="ga-stepper__number" aria-hidden="true">
                {index + 1}
              </span>
              {state === "done" && onSelect ? (
                <button type="button" className="ga-stepper__link" onClick={() => onSelect(index)}>
                  {step}
                  <span className="ga-visually-hidden"> (done)</span>
                </button>
              ) : (
                <span className="ga-stepper__label">{step}</span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
