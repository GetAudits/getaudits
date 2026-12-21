import type { HostConfig } from "../config";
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
 * loaded only when this provider is created. Tokens are held in memory only (risk R9): after a
 * reload the user signs in again, and the hosted UI session usually returns them at once.
 * A mobile code sign-in (009 plan A17) hands its tokens over with `useTokens`; they are kept and
 * renewed with the refresh token like hosted sign-in tokens. The admin scope lets a person change
 * their own password through the platform (009 T29).
 */
const SCOPE = "openid email profile aws.cognito.signin.user.admin";

export async function createCognitoAuth(
  config: HostConfig["cognito"],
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
    automaticSilentRenew: true,
  });

  return {
    kind: "cognito",
    async restore() {
      const user = await manager.getUser();
      return Boolean(user && !user.expired);
    },
    async signIn(options: SignInOptions = {}) {
      await manager.signinRedirect({ state: { returnTo: safeReturnTo(options.returnTo) } });
    },
    async completeSignIn(url: string) {
      const user = await manager.signinRedirectCallback(url);
      return safeReturnTo((user.state as { returnTo?: unknown } | undefined)?.returnTo);
    },
    async useTokens(tokens: CodeTokens) {
      const user = new User({
        id_token: tokens.idToken,
        access_token: tokens.accessToken,
        refresh_token: tokens.refreshToken,
        token_type: "Bearer",
        scope: SCOPE,
        profile: jwtClaims(tokens.idToken) as ConstructorParameters<typeof User>[0]["profile"],
        expires_at: Math.floor(Date.now() / 1000) + tokens.expiresIn,
      });
      await manager.storeUser(user);
      await manager.events.load(user);
    },
    async getAccessToken() {
      const user = await manager.getUser();
      return user && !user.expired ? user.access_token : null;
    },
    async signOut() {
      await manager.removeUser();
      if (config.logoutUrl) {
        const url = new URL(config.logoutUrl);
        url.searchParams.set("client_id", config.clientId);
        url.searchParams.set("logout_uri", `${origin}/login`);
        window.location.assign(url.toString());
      }
    },
  };
}
