export type SignInOptions = {
  /** Path to return to after sign-in. */
  returnTo?: string;
  /** Fake sign-in only: the token subject of the test user. */
  subject?: string;
};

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
  getAccessToken(): Promise<string | null>;
  signOut(): Promise<void>;
}

/** Only same-site paths are followed after sign-in, never another origin. */
export function safeReturnTo(value: unknown): string {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}
