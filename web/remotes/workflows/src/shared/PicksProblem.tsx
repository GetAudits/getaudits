import { Button } from "@getaudits/ui-kit";
import type { ApiProblem } from "../api/errors";

/** Names of people and roles could not load: say so, with a retry, instead of showing ids as
 * "No longer available" (CodeAnt on #406). */
export function PicksProblem({ error, onRetry }: { error: ApiProblem; onRetry: () => void }) {
  return (
    <p className="ga-workflows-notice" role="alert">
      Could not load the names of people and roles: {error.message}{" "}
      <Button size="sm" variant="ghost" onClick={onRetry}>
        Try again
      </Button>
    </p>
  );
}
