import { useCallback, useEffect, useState } from "react";
import { ApiFailure } from "../api/errors";

export type Resource<T> =
  | { status: "loading"; data?: T }
  | { status: "ready"; data: T }
  | { status: "error"; message: string; data?: T };

/**
 * Loads `load` whenever `key` changes, cancelling the previous request; `reload` runs it again.
 * The last data stays while a new load runs, so a page does not flash empty on a filter change.
 */
export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, key: string): Resource<T> & { reload: () => void } {
  const [state, setState] = useState<Resource<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setState((s) => ({ status: "loading", data: s.data }));
    load(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setState({ status: "ready", data });
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const message = error instanceof ApiFailure ? error.problem.message : "Something went wrong. Try again.";
        setState((s) => ({ status: "error", message, data: s.data }));
      },
    );
    return () => controller.abort();
    // `load` changes with every render; `key` says when the request is different.
  }, [key, attempt]);
  const reload = useCallback(() => setAttempt((a) => a + 1), []);
  return { ...state, reload };
}
