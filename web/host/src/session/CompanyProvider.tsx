import { HostProvider, type CompanyRef, type HostApi, type Session } from "@getaudits/host-contract";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createApiClient } from "../api/client";
import { createGrantCache } from "../api/grants";
import type { MeResponse } from "./me";
import { useSession } from "./SessionProvider";

type CompanySelection = {
  company: CompanyRef;
  companies: CompanyRef[];
  selectCompany: (companyId: string) => void;
};

const CompanyContext = createContext<CompanySelection | null>(null);

const storageKey = (userId: string) => `ga.company.${userId}`;

function initialCompany(me: MeResponse): CompanyRef {
  const saved = sessionStorage.getItem(storageKey(me.user.id));
  return me.companies.find((c) => c.id === saved) ?? me.companies[0]!;
}

export type CompanyProviderProps = { me: MeResponse; session: Session; children: ReactNode };

/**
 * Holds the selected company and builds the `HostApi` that remotes read. Switching company
 * updates the `X-Company-Id` header first, then emits `company-changed` (AC-001-01). Needs at
 * least one company in `me.companies`.
 */
export function CompanyProvider({ me, session, children }: CompanyProviderProps) {
  const { auth, apiBase, fetchImpl, bus, signOut } = useSession();
  const [company, setCompany] = useState<CompanyRef>(() => initialCompany(me));
  const companyId = useRef(company.id);

  const grants = useMemo(
    () => createGrantCache({ baseUrl: apiBase, getToken: () => auth.getAccessToken(), fetchImpl }),
    [apiBase, auth, fetchImpl],
  );
  useEffect(() => () => grants.clear(), [grants]);

  const apiClient = useMemo(
    () =>
      createApiClient({
        baseUrl: apiBase,
        getToken: () => auth.getAccessToken(),
        getCompanyId: () => companyId.current,
        onUnauthorized: () => void signOut(),
        grants,
        fetchImpl,
      }),
    [apiBase, auth, fetchImpl, signOut, grants],
  );

  const selectCompany = useCallback(
    (id: string) => {
      const next = me.companies.find((c) => c.id === id);
      if (!next || next.id === companyId.current) return;
      companyId.current = next.id;
      sessionStorage.setItem(storageKey(me.user.id), next.id);
      setCompany(next);
      bus.emit("company-changed", { companyId: next.id });
    },
    [bus, me],
  );

  const host = useMemo<HostApi>(
    () => ({
      session,
      company,
      companies: me.companies,
      entitlement: me.entitlement,
      apiClient,
      on: bus.on,
    }),
    [session, company, me, apiClient, bus],
  );

  const selection = useMemo(
    () => ({ company, companies: me.companies, selectCompany }),
    [company, me.companies, selectCompany],
  );

  return (
    <CompanyContext.Provider value={selection}>
      <HostProvider value={host}>{children}</HostProvider>
    </CompanyContext.Provider>
  );
}

export function useCompanySelection(): CompanySelection {
  const ctx = useContext(CompanyContext);
  if (!ctx) throw new Error("useCompanySelection must be used inside CompanyProvider");
  return ctx;
}
