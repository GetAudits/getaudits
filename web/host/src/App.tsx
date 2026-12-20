import { Spinner, ThemeProvider, ToastProvider } from "@getaudits/ui-kit";
import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";
import type { AuthProvider } from "./auth";
import { AssigneeRoute } from "./remotes/AssigneeRoute";
import { federationLoader, type RemoteLoader } from "./remotes/loader";
import { RemoteArea } from "./remotes/RemoteArea";
import { RemotesProvider } from "./remotes/RemotesProvider";
import { SessionProvider } from "./session/SessionProvider";
import { HomePage, NotAllowedPage, NotFoundPage, RequireSession } from "./shell/pages";

// Only someone signed out needs these; they load on demand (001 plan R1).
const LoginPage = lazy(() => import("./shell/signIn").then((m) => ({ default: m.LoginPage })));
const CallbackPage = lazy(() => import("./shell/signIn").then((m) => ({ default: m.CallbackPage })));

export function HostRoutes() {
  return (
    <Routes>
      <Route
        path="/login"
        element={
          <Suspense fallback={<Spinner label="Loading" />}>
            <LoginPage />
          </Suspense>
        }
      />
      <Route
        path="/auth/callback"
        element={
          <Suspense fallback={<Spinner label="Signing in" />}>
            <CallbackPage />
          </Suspense>
        }
      />
      {/* Public, without sign-in: people outside GetAudits assigned an action (006 plan A21). */}
      <Route path="/assignee" element={<AssigneeRoute />} />
      <Route element={<RequireSession />}>
        <Route index element={<HomePage />} />
        <Route path="not-allowed" element={<NotAllowedPage />} />
        <Route path=":remote/*" element={<RemoteArea />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export type HostAppProps = {
  auth: AuthProvider;
  apiBase: string;
  fetchImpl?: typeof fetch;
  loader?: RemoteLoader;
  manifestUrl?: string;
};

/** The host without its router, so tests can use a memory router. */
export function HostApp({ auth, apiBase, fetchImpl, loader = federationLoader, manifestUrl }: HostAppProps) {
  return (
    <ThemeProvider>
      <ToastProvider>
        <RemotesProvider loader={loader} fetchImpl={fetchImpl} manifestUrl={manifestUrl}>
          <SessionProvider auth={auth} apiBase={apiBase} fetchImpl={fetchImpl}>
            <HostRoutes />
          </SessionProvider>
        </RemotesProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
