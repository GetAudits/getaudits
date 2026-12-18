import { createContext, useContext, useEffect, useRef, type ReactNode } from "react";
import { can } from "./entitlement";
import type { CompanyRef, HostApi, HostEventName, HostEvents } from "./types";

/**
 * One context for the host and every remote. This package is a federation singleton, so the
 * host's provider is the one remotes read.
 */
const HostContext = createContext<HostApi | null>(null);

export type HostProviderProps = { value: HostApi; children: ReactNode };

export function HostProvider({ value, children }: HostProviderProps) {
  return <HostContext.Provider value={value}>{children}</HostContext.Provider>;
}

export function useHost(): HostApi {
  const host = useContext(HostContext);
  if (!host) throw new Error("useHost must be used inside the GetAudits host (HostProvider)");
  return host;
}

export function useCompany(): CompanyRef {
  return useHost().company;
}

/** Whether the user may see the control for an action. The server still checks the request. */
export function useCan(action: string): boolean {
  return can(useHost().entitlement, action);
}

/** Subscribe to a host event for the life of the component, with the latest handler. */
export function useHostEvent<E extends HostEventName>(
  event: E,
  handler: (payload: HostEvents[E]) => void,
): void {
  const host = useHost();
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => host.on(event, (payload) => latest.current(payload)), [host, event]);
}
