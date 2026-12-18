import { ThemeProvider, ToastProvider } from "@getaudits/ui-kit";
import { Route, Routes } from "react-router";
import type { AuthProvider } from "./auth";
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
      <Route element={<RequireSession />}>
        <Route index element={<HomePage />} />
        <Route path="not-allowed" element={<NotAllowedPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export type HostAppProps = { auth: AuthProvider; apiBase: string; fetchImpl?: typeof fetch };

/** The host without its router, so tests can use a memory router. */
export function HostApp({ auth, apiBase, fetchImpl }: HostAppProps) {
  return (
    <ThemeProvider>
      <ToastProvider>
        <SessionProvider auth={auth} apiBase={apiBase} fetchImpl={fetchImpl}>
          <HostRoutes />
        </SessionProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
