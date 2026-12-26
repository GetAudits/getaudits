import { Button, EmptyState, ErrorPanel, PageHeader, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, useEffect } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { Centered } from "./Centered";
import { CompanyProvider } from "../session/CompanyProvider";
import { useSession } from "../session/SessionProvider";
import { useMenu } from "../menu/useMenu";

// The signed-in frame is its own chunk, so the sign-in page does not carry the menu (023 A7).
const loadShell = () => import("./HostShell");
const HostShell = lazy(() => loadShell().then((m) => ({ default: m.HostShell })));

// Signs out after the organisation's minutes without activity; loaded with the frame.
const IdleGuard = lazy(() => import("../session/IdleGuard"));

const PasswordDuePage = lazy(() =>
  import("./account").then((m) => ({ default: m.PasswordDuePage })),
);

const SecondStepDuePage = lazy(() =>
  import("./SecondStep").then((m) => ({ default: m.SecondStepDuePage })),
);

const ERROR_TEXT: Record<string, string> = {
  unknown_user:
    "Your sign-in worked, but there is no GetAudits user for it. Ask an administrator to add you.",
  user_inactive: "Your GetAudits user is archived. Ask an administrator to restore it.",
};

/** Guards the signed-in area: loading, sign-in redirect, error, or the shell. */
export function RequireSession() {
  const { state, reload, signOut } = useSession();
  const location = useLocation();
  const signedOut = state.status === "signed-out";
  // Fetch the frame while the session loads, so nobody waits for one after the other. A failed
  // fetch is reported by the lazy component below, not here.
  useEffect(() => {
    if (!signedOut) loadShell().catch(() => undefined);
  }, [signedOut]);

  if (state.status === "starting" || state.status === "loading") {
    return (
      <Centered>
        <Spinner label="Loading GetAudits" />
      </Centered>
    );
  }
  if (state.status === "signed-out") {
    const returnTo = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/login?returnTo=${returnTo}`} replace />;
  }
  if (state.status === "error") {
    return (
      <Centered>
        <ErrorPanel
          title="GetAudits could not start"
          message={ERROR_TEXT[state.code] ?? state.message}
          code={state.code}
          onRetry={() => void reload()}
        />
        <Button onClick={() => void signOut()}>Sign out</Button>
      </Centered>
    );
  }
  // 031 (FR-031-09): the server answers nothing else until a required second step is set up.
  const { user } = state.me;
  const Due = user.secondStepRequired && !user.secondStepOn ? SecondStepDuePage : user.mustChangePassword ? PasswordDuePage : null;
  // 009 T30 (FR-009-37): an expired password is changed before anything else.
  if (Due) {
    return (
      <Suspense fallback={<Spinner label="Loading" />}>
        <Due />
      </Suspense>
    );
  }
  if (state.me.companies.length === 0) {
    return (
      <Centered>
        <EmptyState
          title="No companies"
          description="You are signed in, but no company is in your scope. Ask an administrator."
          action={<Button onClick={() => void signOut()}>Sign out</Button>}
        />
      </Centered>
    );
  }
  return (
    <CompanyProvider me={state.me} session={state.session}>
      <Suspense
        fallback={
          <Centered>
            <Spinner label="Loading GetAudits" />
          </Centered>
        }
      >
        <HostShell />
        <IdleGuard />
      </Suspense>
    </CompanyProvider>
  );
}

/**
 * Landing: the team page once and then get started when it applies (033, 008), then the Brief for a user who may open analytics
 * (015 FR-015-01), else the first module the user may use; otherwise says there is none.
 */
/** Session key: get started has been shown in this browser session (008 plan A8). */
export const GET_STARTED_SHOWN = "ga.getStarted";
/** Browser key: this person was offered to invite their team, once (033, FR-033-08). */
export const TEAM_OFFERED = "ga.teamOffered";

/** Storage may be switched off; then the offer is not made again and again. */
function teamOffered(): boolean {
  try {
    return localStorage.getItem(TEAM_OFFERED) !== null;
  } catch {
    return true;
  }
}

export function HomePage() {
  const { items } = useMenu();
  const { state } = useSession();
  // A user who must get started lands there once per session; the forms remote does the rest.
  const getStarted =
    state.status === "ready" &&
    state.me.getStarted?.required &&
    !sessionStorage.getItem(GET_STARTED_SHOWN);
  // A new organisation is first asked who audits with them; that page leads on to get started.
  const canInvite = items.find((item) => item.id === "joining")?.children?.some((c) => c.id === "joining/invitations");
  const askForTeam = Boolean(getStarted && canInvite && !teamOffered());
  useEffect(() => {
    if (getStarted) sessionStorage.setItem(GET_STARTED_SHOWN, "1");
    if (askForTeam) localStorage.setItem(TEAM_OFFERED, "1");
  });
  if (askForTeam) return <Navigate to="/joining/team" replace />;
  if (getStarted) return <Navigate to="/forms/get-started" replace />;
  const analytics = items.find((item) => item.id === "analytics");
  // The Brief is analytics' own page; the module's link is its first page, so do not add to it.
  if (analytics) return <Navigate to={analytics.children?.find((c) => c.id === "analytics/brief")?.href ?? "/analytics/brief"} replace />;
  if (items[0]) return <Navigate to={items[0].href} replace />;
  return (
    <>
      <PageHeader title="Home" />
      <p>No modules are available to you yet. Ask an administrator if you need access.</p>
    </>
  );
}

const GoToToday = () => (
  <Link className="ga-button ga-button--primary" to="/">
    Go to Today
  </Link>
);

export function NotAllowedPage() {
  return (
    <>
      <PageHeader title="Not allowed" description="You do not have access to this module. Ask an administrator if you need it." />
      <GoToToday />
    </>
  );
}

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" description="The address may be mistyped, or the page may have moved." />
      <GoToToday />
    </>
  );
}
