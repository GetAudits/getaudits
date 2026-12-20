import { ThemeProvider, ToastProvider } from "@getaudits/ui-kit";
import { Route, Routes } from "react-router";
import type { AuthProvider } from "./auth";
import { AssigneeRoute } from "./remotes/AssigneeRoute";
import { federationLoader, type RemoteLoader } from "./remotes/loader";
import { RemoteArea } from "./remotes/RemoteArea";
import { RemotesProvider } from "./remotes/RemotesProvider";
import { SessionProvider } from "./session/SessionProvider";
import {
  CallbackPage,
  HomePage,
  LoginPage,
  NotAllowedPage,
  NotFoundPage,
  RequireSession,
} from "./shell/pages";

export function HostRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/auth/callback" element={<CallbackPage />} />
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
