import { HostProvider, type CompanyRef, type ExposedModule, type HostApi, type Session } from "@getaudits/host-contract";
import { setDateFormat } from "@getaudits/ui-kit";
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
import { useOptionalRemotes } from "../remotes/RemotesProvider";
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

  // Another remote's exposed module (006 T17): only remotes in the loaded manifest, and only
  // plain module names other than App, so a remote cannot reach a path or the host's own loads.
  const remotes = useOptionalRemotes();
  const remotesRef = useRef(remotes);
  remotesRef.current = remotes;
  const loadModule = useCallback(async (remote: string, exposed: string): Promise<ExposedModule> => {
    const ctx = remotesRef.current;
    const listed = ctx?.state.status === "ready" && ctx.state.manifest.remotes.some((r) => r.name === remote);
    if (!ctx || !listed) throw new Error(`Module ${remote} is not available`);
    if (!/^[A-Za-z][A-Za-z0-9]*$/.test(exposed) || exposed === "App") {
      throw new Error(`${exposed} is not a module name another module can load`);
    }
    return ctx.loader.loadExposed(remote, exposed);
  }, []);

  const host = useMemo<HostApi>(
    () => ({
      session,
      company,
      companies: me.companies,
      entitlement: me.entitlement,
      apiClient,
      on: bus.on,
      loadModule,
      notificationsChanged: () => bus.emit("notifications-changed", {}),
    }),
    [session, company, me, apiClient, bus, loadModule],
  );

  const selection = useMemo(
    () => ({ company, companies: me.companies, selectCompany }),
    [company, me.companies, selectCompany],
  );

  // 009 T17 (FR-009-20): every date the kit writes follows the tenant's format.
  setDateFormat(session.governance?.dateFormat);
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
