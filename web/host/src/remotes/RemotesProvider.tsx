import type { RemotesManifest } from "@getaudits/host-contract";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { RemoteLoader } from "./loader";
import { ManifestError, fetchRemotesManifest } from "./manifest";

export type RemotesState =
  | { status: "loading" }
  | { status: "ready"; manifest: RemotesManifest }
  | { status: "error"; message: string; problems: string[] };

type RemotesContextValue = { state: RemotesState; loader: RemoteLoader; reload: () => void };

const RemotesContext = createContext<RemotesContextValue | null>(null);

export type RemotesProviderProps = {
  loader: RemoteLoader;
  fetchImpl?: typeof fetch;
  manifestUrl?: string;
  children: ReactNode;
};

/** Loads `/remotes.json` once per page and registers its remotes with the federation runtime. */
export function RemotesProvider({ loader, fetchImpl, manifestUrl, children }: RemotesProviderProps) {
  const [state, setState] = useState<RemotesState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    setState({ status: "loading" });
    fetchRemotesManifest(fetchImpl, manifestUrl)
      .then((manifest) => {
        loader.register(manifest.remotes);
        if (live) setState({ status: "ready", manifest });
      })
      .catch((error: unknown) => {
        if (!live) return;
        const message = error instanceof Error ? error.message : "Module list could not be loaded";
        setState({ status: "error", message, problems: error instanceof ManifestError ? error.problems : [] });
      });
    return () => {
      live = false;
    };
  }, [loader, fetchImpl, manifestUrl, attempt]);

  const reload = useCallback(() => setAttempt((a) => a + 1), []);
  const value = useMemo(() => ({ state, loader, reload }), [state, loader, reload]);
  return <RemotesContext.Provider value={value}>{children}</RemotesContext.Provider>;
}

/** The remotes context, or null outside a RemotesProvider. */
export function useOptionalRemotes(): RemotesContextValue | null {
  return useContext(RemotesContext);
}

export function useRemotes(): RemotesContextValue {
  const ctx = useContext(RemotesContext);
  if (!ctx) throw new Error("useRemotes must be used inside RemotesProvider");
  return ctx;
}
