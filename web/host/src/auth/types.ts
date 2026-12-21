export type SignInOptions = {
  /** Path to return to after sign-in. */
  returnTo?: string;
  /** Fake sign-in only: the token subject of the test user. */
  subject?: string;
};

/** Tokens from a mobile code sign-in, answered through the platform (009 plan A17). */
export type CodeTokens = {
  idToken: string;
  accessToken: string;
  refreshToken: string;
  expiresIn: number;
};

/** The claims of a JWT, unverified: only for the holder's own display and storage needs. */
export function jwtClaims(token: string): Record<string, unknown> {
  const part = token.split(".")[1] ?? "";
  const json = atob(
    part
      .replace(/-/g, "+")
      .replace(/_/g, "/")
      .padEnd(Math.ceil(part.length / 4) * 4, "="),
  );
  return JSON.parse(json) as Record<string, unknown>;
}

/**
 * Sign-in for the host. Tokens stay in host memory; remotes never see them (FR-001-01).
 * `cognito` is the real one; `fake` exists only in local and test builds.
 */
export interface AuthProvider {
  readonly kind: "cognito" | "fake";
  /** Resume a session if one is held; true when signed in. */
  restore(): Promise<boolean>;
  /** Start sign-in; Cognito leaves the page for the hosted UI. */
  signIn(options?: SignInOptions): Promise<void>;
  /** Finish sign-in on the callback URL; returns the path to go back to. */
  completeSignIn(url: string): Promise<string>;
  /** Keep the tokens of a mobile code sign-in (009 T30) as the session's own. */
  useTokens(tokens: CodeTokens): Promise<void>;
  getAccessToken(): Promise<string | null>;
  signOut(): Promise<void>;
}

/** Only same-site paths are followed after sign-in, never another origin. */
export function safeReturnTo(value: unknown): string {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//")
    ? value
    : "/";
}
