import { EmptyState, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { Suspense, lazy, useMemo, useState, type ComponentType } from "react";
import { Link, useNavigate } from "react-router";
import { readApiError } from "../api/client";
import type { CodeTokens } from "../auth/types";
import { useSession } from "../session/SessionProvider";
import { Centered } from "../shell/Centered";
import { RemoteBoundary } from "./RemoteBoundary";
import { useRemotes } from "./RemotesProvider";

export const JOIN_REMOTE = "joining";
export const JOIN_MODULE = "JoinPage";

type Joined = { email: string; password: string; kind: "person" | "company" | "staff" };
type JoinPageProps = {
  signedInAs: string | null;
  onSignOut: () => Promise<void>;
  onJoined: (joined: Joined) => Promise<void>;
};

/**
 * Route `/join`, outside sign-in: the joining remote's page behind the link in an invitation (033).
 * The remote makes the account; the host signs the person in, because a remote never holds a token.
 */
export function JoinRoute() {
  const { state, loader, reload } = useRemotes();
  const session = useSession();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState<{ message: string; kind: Joined["kind"] } | null>(null);
  const listed = state.status === "ready" && state.manifest.remotes.some((r) => r.name === JOIN_REMOTE);
  const Page = useMemo<ComponentType<JoinPageProps> | null>(
    () =>
      listed
        ? lazy(async () => {
            const mod = await loader.loadExposed(JOIN_REMOTE, JOIN_MODULE);
            if (typeof mod.default !== "function") throw new Error("The invitation page is not available");
            return { default: mod.default as ComponentType<JoinPageProps> };
          })
        : null,
    [listed, loader, attempt],
  );

  async function onJoined({ email, password, kind }: Joined) {
    try {
      const res = await session.fetchImpl(`${session.apiBase}/api/platform/sign-in/password`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!res.ok) throw new Error((await readApiError(res)).message);
      const { tokens } = (await res.json()) as { tokens?: CodeTokens };
      if (!tokens) throw new Error("Sign in to carry on.");
      await session.auth.useTokens(tokens);
      await session.reload();
      navigate(`/joining/welcome?as=${kind}`, { replace: true });
    } catch (error) {
      setFailed({ message: error instanceof Error && error.message ? error.message : "Could not reach GetAudits.", kind });
    }
  }

  if (failed !== null) {
    return (
      <Centered>
        <EmptyState
          title="You have joined, but we could not sign you in"
          description={`${failed.message} Your account is ready, with the password you chose.`}
          action={<Link to={failed.kind === "staff" ? "/staff/sign-in" : "/login"}>Sign in</Link>}
        />
      </Centered>
    );
  }
  if (state.status === "loading" || session.state.status === "starting") return <Spinner label="Loading" />;
  if (state.status === "error") {
    return (
      <Centered>
        <ErrorPanel title="This page could not be loaded" message={state.message} onRetry={reload} />
      </Centered>
    );
  }
  if (!Page) {
    return (
      <Centered>
        <EmptyState title="This page is not available" description="Open the link in your invitation again in a few minutes." />
      </Centered>
    );
  }
  const signedInAs = session.state.status === "ready" ? (session.state.me.user.email ?? session.state.me.user.name) : null;
  return (
    <RemoteBoundary label="Your invitation" onRetry={() => setAttempt((a) => a + 1)}>
      <Suspense fallback={<Spinner label="Loading" />}>
        <Page signedInAs={signedInAs} onSignOut={() => session.signOut()} onJoined={onJoined} />
      </Suspense>
    </RemoteBoundary>
  );
}
