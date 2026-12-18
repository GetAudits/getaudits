import type { HostEventName, HostEvents, Unsubscribe } from "./types";

export type EventBus<Events extends Record<string, unknown> = HostEvents> = {
  on<E extends keyof Events>(event: E, handler: (payload: Events[E]) => void): Unsubscribe;
  emit<E extends keyof Events>(event: E, payload: Events[E]): void;
  /** Number of handlers for an event; for tests and leak checks. */
  count(event: keyof Events): number;
};

/**
 * Typed publish and subscribe. A handler that throws is reported and does not stop the others,
 * so one remote cannot break another. Unsubscribe is safe to call more than once.
 */
export function createEventBus<Events extends Record<string, unknown> = HostEvents>(
  onHandlerError: (error: unknown, event: keyof Events) => void = (error, event) =>
    console.error(`host event handler for "${String(event)}" failed`, error),
): EventBus<Events> {
  const handlers = new Map<keyof Events, Set<(payload: never) => void>>();
  return {
    on(event, handler) {
      let set = handlers.get(event);
      if (!set) {
        set = new Set();
        handlers.set(event, set);
      }
      const entry = handler as (payload: never) => void;
      set.add(entry);
      return () => {
        set.delete(entry);
      };
    },
    emit(event, payload) {
      for (const handler of [...(handlers.get(event) ?? [])]) {
        try {
          (handler as (p: typeof payload) => void)(payload);
        } catch (error) {
          onHandlerError(error, event);
        }
      }
    },
    count(event) {
      return handlers.get(event)?.size ?? 0;
    },
  };
}

export const HOST_EVENTS: readonly HostEventName[] = ["company-changed", "signed-out"];
