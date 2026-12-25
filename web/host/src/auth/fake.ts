import { startActivity } from "../session/activity";
import {
  jwtClaims,
  safeReturnTo,
  type AuthProvider,
  type CodeTokens,
  type SignInOptions,
} from "./types";

/**
 * Text that only the fake sign-in contains. The production build check
 * (scripts/check-no-fake-auth.mjs) fails when it appears in a bundle.
 */
export const FAKE_AUTH_MARKER = "getaudits-fake-auth: local and test sign-in, never production";

const SUBJECT_KEY = "ga.fake.subject";
/** The session id every token of one sign-in carries, as Cognito's `origin_jti` (031). */
const SESSION_KEY = "ga.fake.session";

type TokenResponse = { access_token: string; expires_in?: number };

/**
 * Local and test sign-in against the fake issuer (`POST {issuer}/token` with `{ sub }`). Keeps the
 * token in memory and only the test user's subject in session storage, so a reload stays signed in.
 */
export class FakeAuthProvider implements AuthProvider {
  readonly kind = "fake" as const;
  private token: string | null = null;
  private expiresAt = 0;

  constructor(
    private readonly issuerUrl: string,
    private readonly fetchImpl: typeof fetch = (...args) => fetch(...args),
    private readonly storage: Storage = sessionStorage,
  ) {
    console.warn(FAKE_AUTH_MARKER);
  }

  async restore(): Promise<boolean> {
    const subject = this.storage.getItem(SUBJECT_KEY);
    if (!subject) return false;
    try {
      await this.fetchToken(subject);
      return true;
    } catch {
      this.storage.removeItem(SUBJECT_KEY);
      return false;
    }
  }

  async signIn(options: SignInOptions = {}): Promise<void> {
    const subject = options.subject?.trim();
    if (!subject) throw new Error("Enter the test user's subject");
    this.storage.setItem(SESSION_KEY, crypto.randomUUID());
    await this.fetchToken(subject);
    this.storage.setItem(SUBJECT_KEY, subject);
    startActivity();
  }

  async completeSignIn(url: string): Promise<string> {
    return safeReturnTo(new URL(url).searchParams.get("returnTo"));
  }

  /** The platform's fake identity mints the token from this issuer; its subject keeps a reload signed in. */
  async useTokens(tokens: CodeTokens): Promise<void> {
    const { sub: subject, origin_jti: session } = jwtClaims(tokens.accessToken);
    if (typeof subject !== "string" || !subject) throw new Error("The token has no subject");
    this.token = tokens.accessToken;
    this.expiresAt = Date.now() + Math.max(tokens.expiresIn - 30, 1) * 1000;
    this.storage.setItem(SUBJECT_KEY, subject);
    if (typeof session === "string") this.storage.setItem(SESSION_KEY, session);
    startActivity();
  }

  async getAccessToken(): Promise<string | null> {
    if (!this.token) return null;
    if (Date.now() >= this.expiresAt) {
      const subject = this.storage.getItem(SUBJECT_KEY);
      if (!subject) return null;
      await this.fetchToken(subject);
    }
    return this.token;
  }

  async signOut(): Promise<void> {
    this.token = null;
    this.expiresAt = 0;
    this.storage.removeItem(SUBJECT_KEY);
    this.storage.removeItem(SESSION_KEY);
  }

  private async fetchToken(subject: string): Promise<void> {
    const res = await this.fetchImpl(`${this.issuerUrl.replace(/\/$/, "")}/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sub: subject, origin_jti: this.storage.getItem(SESSION_KEY) ?? undefined }),
    });
    if (!res.ok) throw new Error(`Fake issuer refused sign-in (${res.status})`);
    const body = (await res.json()) as TokenResponse;
    this.token = body.access_token;
    // Renew a little before expiry.
    this.expiresAt = Date.now() + Math.max((body.expires_in ?? 3600) - 30, 1) * 1000;
  }
}
