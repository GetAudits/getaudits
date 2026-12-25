import type { HostConfig } from "../config";
import { readActivity, startActivity } from "../session/activity";
import {
  jwtClaims,
  safeReturnTo,
  type AuthProvider,
  type CodeTokens,
  type SignInOptions,
} from "./types";

type OidcModule = typeof import("oidc-client-ts");

/**
 * Cognito hosted UI with authorization code and PKCE (plan A2), through `oidc-client-ts`, which is
 * loaded only when this provider is created. Tokens are held in memory only (risk R9). GetAudits'
 * own sign-ins (email and password, mobile code) hand their tokens over with `useTokens`; the
 * platform keeps their refresh token in a cookie page scripts cannot read, and answers new tokens
 * for it, which is how a page refresh, a new tab and an expired token carry on. The admin scope
 * lets a person change their own password through the platform (009 T29).
 */
/** Renewed this long before a token expires, so a request never leaves with a dying one. */
const RENEW_SECONDS = 60;
const SCOPE = "openid email profile aws.cognito.signin.user.admin";

export async function createCognitoAuth(
  config: HostConfig["cognito"],
  platform: { apiBase: string; fetchImpl?: typeof fetch },
  origin: string = window.location.origin,
  load: () => Promise<OidcModule> = () => import("oidc-client-ts"),
): Promise<AuthProvider> {
  const { User, UserManager, WebStorageStateStore, InMemoryWebStorage } = await load();
  const memory = new InMemoryWebStorage();
  const manager = new UserManager({
    authority: config.authority,
    client_id: config.clientId,
    redirect_uri: `${origin}/auth/callback`,
    post_logout_redirect_uri: `${origin}/login`,
    response_type: "code",
    scope: SCOPE,
    userStore: new WebStorageStateStore({ store: memory }),
    stateStore: new WebStorageStateStore({ store: sessionStorage }),
    // Renewed when a token is asked for, below.
    automaticSilentRenew: false,
  });
  const fetchImpl: typeof fetch = platform.fetchImpl ?? ((...args) => fetch(...args));
  const session = (step: "refresh" | "end", token?: string) =>
    fetchImpl(`${platform.apiBase}/api/platform/sign-in/${step}`, {
      method: "POST",
      headers: { Accept: "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: "same-origin",
    });

  async function keep(tokens: CodeTokens): Promise<void> {
    await manager.storeUser(
      new User({
        id_token: tokens.idToken,
        access_token: tokens.accessToken,
        token_type: "Bearer",
        scope: SCOPE,
        profile: jwtClaims(tokens.idToken) as ConstructorParameters<typeof User>[0]["profile"],
        expires_at: Math.floor(Date.now() / 1000) + tokens.expiresIn,
      }),
    );
  }

  /** False when the session is over; throws when the platform cannot be reached. */
  async function askAgain(): Promise<boolean> {
    const held = await manager.getUser();
    const res = await session("refresh");
    if (res.status === 401) {
      await manager.removeUser();
      return false;
    }
    if (!res.ok) throw new Error("GetAudits could not check your sign-in. Try again.");
    const tokens = (await res.json()) as CodeTokens;
    // Someone else signed in in another tab: this tab's page is not theirs.
    if (held && held.profile.sub !== jwtClaims(tokens.idToken).sub) {
      await manager.removeUser();
      return false;
    }
    await keep(tokens);
    return true;
  }

  // Requests that need a new token at the same moment share one renewal.
  let renewing: Promise<boolean> | null = null;
  const renew = () => {
    renewing ??= askAgain().finally(() => {
      renewing = null;
    });
    return renewing;
  };

  return {
    kind: "cognito",
    async restore() {
      const user = await manager.getUser();
      if (user && !user.expired) return true;
      // Nobody has signed in here, or they signed out: no need to ask.
      return readActivity() ? renew() : false;
    },
    async signIn(options: SignInOptions = {}) {
      await manager.signinRedirect({ state: { returnTo: safeReturnTo(options.returnTo) } });
    },
    async completeSignIn(url: string) {
      const user = await manager.signinRedirectCallback(url);
      startActivity();
      return safeReturnTo((user.state as { returnTo?: unknown } | undefined)?.returnTo);
    },
    async useTokens(tokens: CodeTokens) {
      await keep(tokens);
      startActivity();
    },
    async getAccessToken() {
      const user = await manager.getUser();
      if (!user) return null;
      if ((user.expires_in ?? 0) > RENEW_SECONDS) return user.access_token;
      try {
        // A hosted sign-in holds its own refresh token; ours is in the platform's cookie.
        if (user.refresh_token) return (await manager.signinSilent())?.access_token ?? null;
        if (!(await renew())) return null;
        return (await manager.getUser())?.access_token ?? null;
      } catch {
        // Offline, for example: use what is left of the token held.
        return user.expired ? null : user.access_token;
      }
    },
    async signOut() {
      const user = await manager.getUser();
      const hosted = Boolean(user?.refresh_token);
      await manager.removeUser();
      // Signed out here even when the platform cannot be reached. The token says which session
      // leaves the list of who is signed in (031).
      if (!hosted) await session("end", user?.access_token).catch(() => undefined);
      // Only a hosted sign-in has a hosted session to end.
      else if (config.logoutUrl) {
        const url = new URL(config.logoutUrl);
        url.searchParams.set("client_id", config.clientId);
        url.searchParams.set("logout_uri", `${origin}/login`);
        window.location.assign(url.toString());
      }
    },
  };
}
