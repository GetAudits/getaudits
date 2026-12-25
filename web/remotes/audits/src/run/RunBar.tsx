import { Button } from "@getaudits/ui-kit";

export type RunBarProps = {
  answered: number;
  required: number;
  /** The next required question without an answer, or null when all are answered. */
  next: string | null;
  onNext: (questionId: string) => void;
  onSubmit: () => void;
  submitting: boolean;
  disabled: boolean;
};

/**
 * The bar at the bottom of an audit on a phone (029 FR-029-06): how far along it is, and the one
 * thing to do next, where a thumb reaches. It leads to each open question, then submits.
 */
export function RunBar({ answered, required, next, onNext, onSubmit, submitting, disabled }: RunBarProps) {
  const left = required - answered;
  return (
    <div className="ga-audits-run-bar" role="group" aria-label="Audit progress">
      <p>
        <strong>{left > 0 ? `${left} left` : "All answered"}</strong>
        <span>{`${answered} of ${required} required`}</span>
      </p>
      {next ? (
        <Button variant="primary" onClick={() => onNext(next)}>
          Next open question
        </Button>
      ) : (
        <Button variant="primary" loading={submitting} disabled={disabled} onClick={onSubmit}>
          Submit audit
        </Button>
      )}
    </div>
  );
}
