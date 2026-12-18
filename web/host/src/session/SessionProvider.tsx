import { createEventBus, type EventBus, type Session } from "@getaudits/host-contract";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { createApiClient, readApiError } from "../api/client";
import type { AuthProvider, SignInOptions } from "../auth";
import { toSession, type MeResponse } from "./me";

export type SessionState =
  | { status: "starting" }
  | { status: "signed-out" }
  | { status: "loading" }
  | { status: "ready"; me: MeResponse; session: Session }
  | { status: "error"; code: string; message: string };

export type SessionContextValue = {
  state: SessionState;
  auth: AuthProvider;
  apiBase: string;
  fetchImpl: typeof fetch;
  /** One bus per host page; remotes subscribe through `HostApi.on`. */
  bus: EventBus;
  reload: () => Promise<void>;
  signIn: (options?: SignInOptions) => Promise<void>;
  /** Emits `signed-out` first, so remotes can drop their state, then ends the session. */
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionContextValue | null>(null);

// One function for the life of the page: a default created per render would change `reload` on
// every render and loop the effect below.
const browserFetch: typeof fetch = (...args) => fetch(...args);

export type SessionProviderProps = {
  auth: AuthProvider;
  apiBase: string;
  fetchImpl?: typeof fetch;
  children: ReactNode;
};

/** Restores the sign-in, loads `GET /api/platform/me`, and holds the result for the host. */
export function SessionProvider({
  auth,
  apiBase,
  fetchImpl = browserFetch,
  children,
}: SessionProviderProps) {
  const [state, setState] = useState<SessionState>({ status: "starting" });
  const [bus] = useState(() => createEventBus());

  const reload = useCallback(async () => {
    setState({ status: "loading" });
    try {
      if (!(await auth.restore())) {
        setState({ status: "signed-out" });
        return;
      }
      const client = createApiClient({
        baseUrl: apiBase,
        getToken: () => auth.getAccessToken(),
        getCompanyId: () => null,
        fetchImpl,
      });
      const res = await client.fetch("/api/platform/me");
      if (res.status === 401) {
        setState({ status: "signed-out" });
        return;
      }
      if (!res.ok) {
        setState({ status: "error", ...(await readApiError(res)) });
        return;
      }
      const me = (await res.json()) as MeResponse;
      setState({ status: "ready", me, session: toSession(me) });
    } catch (error) {
      setState({
        status: "error",
        code: "network",
        message: error instanceof Error ? error.message : "Could not reach GetAudits",
      });
    }
  }, [auth, apiBase, fetchImpl]);

  const signIn = useCallback(
    async (options?: SignInOptions) => {
      await auth.signIn(options);
      // Cognito has left the page by now; the fake sign-in has a token, so load the session.
      if (auth.kind === "fake") await reload();
    },
    [auth, reload],
  );

  const signOut = useCallback(async () => {
    bus.emit("signed-out", {});
    await auth.signOut();
    setState({ status: "signed-out" });
  }, [auth, bus]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const value = useMemo(
    () => ({ state, auth, apiBase, fetchImpl, bus, reload, signIn, signOut }),
    [state, auth, apiBase, fetchImpl, bus, reload, signIn, signOut],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside SessionProvider");
  return ctx;
}
