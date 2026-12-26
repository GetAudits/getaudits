import { Spinner, ThemeProvider, ToastProvider } from "@getaudits/ui-kit";
import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";
import type { AuthProvider } from "./auth";
import { federationLoader, type RemoteLoader } from "./remotes/loader";
import { RemoteArea } from "./remotes/RemoteArea";
import { RemotesProvider } from "./remotes/RemotesProvider";
import { SessionProvider } from "./session/SessionProvider";
import { HomePage, NotAllowedPage, NotFoundPage, RequireSession } from "./shell/pages";

// Only someone signed out needs these; they load on demand (001 plan R1).
const LoginPage = lazy(() => import("./shell/signIn").then((m) => ({ default: m.LoginPage })));
const CallbackPage = lazy(() =>
  import("./shell/signIn").then((m) => ({ default: m.CallbackPage })),
);
const TenantLoginPage = lazy(() =>
  import("./shell/signIn").then((m) => ({ default: m.TenantLoginPage })),
);
const SignUpPage = lazy(() =>
  import("./shell/SignUpPage").then((m) => ({ default: m.SignUpPage })),
);
const ForgotPasswordPage = lazy(() =>
  import("./shell/passwordReset").then((m) => ({ default: m.ForgotPasswordPage })),
);
const ResetPasswordPage = lazy(() =>
  import("./shell/passwordReset").then((m) => ({ default: m.ResetPasswordPage })),
);
const AccountPage = lazy(() => import("./shell/account").then((m) => ({ default: m.AccountPage })));
const AreasPage = lazy(() => import("./shell/AreasPage"));
// Lazy since 009 T30, to keep the first load in budget: only outside assignees open it.
const AssigneeRoute = lazy(() =>
  import("./remotes/AssigneeRoute").then((m) => ({ default: m.AssigneeRoute })),
);
const JoinRoute = lazy(() => import("./remotes/JoinRoute").then((m) => ({ default: m.JoinRoute })));
const wait = <Spinner label="Loading" />;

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
        path="/staff/sign-in"
        element={
          <Suspense fallback={wait}>
            <LoginPage staff />
          </Suspense>
        }
      />
      <Route
        path="/sign-up"
        element={
          <Suspense fallback={wait}>
            <SignUpPage />
          </Suspense>
        }
      />
      {/* Public: a new password for someone who forgot theirs, and the page behind the link (034). */}
      <Route
        path="/forgot-password"
        element={
          <Suspense fallback={wait}>
            <ForgotPasswordPage />
          </Suspense>
        }
      />
      <Route
        path="/reset-password"
        element={
          <Suspense fallback={wait}>
            <ResetPasswordPage />
          </Suspense>
        }
      />
      <Route
        path="/login/:tenantCode"
        element={
          <Suspense fallback={wait}>
            <TenantLoginPage />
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
      <Route
        path="/assignee"
        element={
          <Suspense fallback={wait}>
            <AssigneeRoute />
          </Suspense>
        }
      />
      {/* Public: the page behind the link in an invitation (033). */}
      <Route
        path="/join"
        element={
          <Suspense fallback={wait}>
            <JoinRoute />
          </Suspense>
        }
      />
      <Route element={<RequireSession />}>
        <Route index element={<HomePage />} />
        <Route path="not-allowed" element={<NotAllowedPage />} />
        <Route
          path="account"
          element={
            <Suspense fallback={wait}>
              <AccountPage />
            </Suspense>
          }
        />
        <Route
          path="home"
          element={
            <Suspense fallback={wait}>
              <AreasPage />
            </Suspense>
          }
        />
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
export function HostApp({
  auth,
  apiBase,
  fetchImpl,
  loader = federationLoader,
  manifestUrl,
}: HostAppProps) {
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
