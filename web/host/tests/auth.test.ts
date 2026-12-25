import { describe, expect, it, vi } from "vitest";
import { createCognitoAuth } from "../src/auth/cognito";
import { FakeAuthProvider } from "../src/auth/fake";
import { safeReturnTo } from "../src/auth/types";
import { ACTIVITY_KEY, idleLeft, markActive, readActivity } from "../src/session/activity";
import { toSession } from "../src/session/me";
import { json, makeMe } from "./fixtures";

describe("FakeAuthProvider", () => {
  function setup() {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    const fetchImpl = vi.fn(async () => json({ access_token: "fake-token", expires_in: 3600 }));
    return {
      fetchImpl,
      auth: new FakeAuthProvider("http://localhost:8099/", fetchImpl, sessionStorage),
    };
  }

  it("signs in against the fake issuer and keeps the token in memory", async () => {
    const { auth, fetchImpl } = setup();
    expect(await auth.restore()).toBe(false);
    await auth.signIn({ subject: "admin" });
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://localhost:8099/token");
    expect(JSON.parse(String(init.body))).toEqual({ sub: "admin", origin_jti: expect.any(String) });
    expect(await auth.getAccessToken()).toBe("fake-token");
    expect(sessionStorage.getItem("ga.fake.subject")).toBe("admin");
    expect(JSON.stringify(sessionStorage)).not.toContain("fake-token");
  });

  it("restores after a reload and signs out", async () => {
    const first = setup();
    await first.auth.signIn({ subject: "auditor" });
    const second = setup();
    expect(await second.auth.restore()).toBe(true);
    expect(await second.auth.getAccessToken()).toBe("fake-token");
    await second.auth.signOut();
    expect(await second.auth.getAccessToken()).toBeNull();
    expect(await second.auth.restore()).toBe(false);
  });

  it("needs a subject and reports a refusal", async () => {
    const { auth, fetchImpl } = setup();
    await expect(auth.signIn({ subject: " " })).rejects.toThrow(/subject/);
    fetchImpl.mockResolvedValueOnce(json({}, 400));
    await expect(auth.signIn({ subject: "nobody" })).rejects.toThrow(/400/);
  });
});

describe("Cognito sign-in", () => {
  it("uses authorization code with PKCE, memory token storage and the callback route", async () => {
    const settings: Record<string, unknown>[] = [];
    const memoryStores: unknown[] = [];
    class InMemoryWebStorage {
      constructor() {
        memoryStores.push(this);
      }
    }
    class WebStorageStateStore {
      constructor(public args: { store: unknown }) {}
    }
    const signinRedirect = vi.fn();
    class UserManager {
      constructor(s: Record<string, unknown>) {
        settings.push(s);
      }
      getUser = vi.fn(async () => ({
        expired: false,
        expires_in: 3600,
        access_token: "cognito-token",
      }));
      signinRedirect = signinRedirect;
      signinRedirectCallback = vi.fn(async () => ({ state: { returnTo: "//evil.example" } }));
      removeUser = vi.fn();
    }
    const load = async () => ({ UserManager, WebStorageStateStore, InMemoryWebStorage }) as never;
    const auth = await createCognitoAuth(
      { authority: "https://issuer.example.test/pool", clientId: "client-1", logoutUrl: "" },
      { apiBase: "" },
      "https://app.example.test",
      load,
    );
    const s = settings[0]!;
    expect(s.response_type).toBe("code");
    expect(s.redirect_uri).toBe("https://app.example.test/auth/callback");
    expect((s.userStore as WebStorageStateStore).args.store).toBe(memoryStores[0]);
    expect(await auth.getAccessToken()).toBe("cognito-token");
    await auth.signIn({ returnTo: "/configuration" });
    expect(signinRedirect).toHaveBeenCalledWith({ state: { returnTo: "/configuration" } });
    expect(await auth.completeSignIn("https://app.example.test/auth/callback?code=x")).toBe("/");
  });

  it("keeps a mobile code sign-in's tokens as the session and asks for the admin scope", async () => {
    const stored: unknown[] = [];
    let scope = "";
    class InMemoryWebStorage {}
    class WebStorageStateStore {
      constructor(public args: { store: unknown }) {}
    }
    class User {
      constructor(public args: Record<string, unknown>) {}
    }
    class UserManager {
      constructor(s: Record<string, unknown>) {
        scope = String(s.scope);
      }
      storeUser = vi.fn(async (user: unknown) => void stored.push(user));
    }
    const load = async () =>
      ({ User, UserManager, WebStorageStateStore, InMemoryWebStorage }) as never;
    const auth = await createCognitoAuth(
      { authority: "https://i.example.test/p", clientId: "c", logoutUrl: "" },
      { apiBase: "" },
      "https://app.example.test",
      load,
    );
    expect(scope.split(" ")).toContain("aws.cognito.signin.user.admin");
    const idToken = `h.${btoa(JSON.stringify({ sub: "s-1", email: "ana@example.test" }))}.s`;
    await auth.useTokens({ idToken, accessToken: "a", expiresIn: 3600 });
    const user = stored[0] as User;
    expect(user.args).toMatchObject({
      access_token: "a",
      token_type: "Bearer",
    });
    // The refresh token stays in the platform's cookie, out of the page.
    expect(user.args).not.toHaveProperty("refresh_token");
    expect(user.args.profile).toEqual({ sub: "s-1", email: "ana@example.test" });
    expect(Number(user.args.expires_at)).toBeGreaterThan(Date.now() / 1000 + 3500);
  });
});

describe("staying signed in", () => {
  const jwt = (sub: string) => `h.${btoa(JSON.stringify({ sub }))}.s`;
  const answer = (sub: string, accessToken: string, expiresIn = 3600) =>
    json({ idToken: jwt(sub), accessToken, expiresIn });

  /** A small stand-in for oidc-client-ts that keeps one user in memory, as the real one does. */
  async function setup(fetchImpl: ReturnType<typeof vi.fn>, logoutUrl = "") {
    type Args = { access_token: string; expires_at: number; profile: { sub: string } };
    class User {
      constructor(public args: Args) {}
      get access_token() {
        return this.args.access_token;
      }
      get profile() {
        return this.args.profile;
      }
      get expires_in() {
        return this.args.expires_at - Math.floor(Date.now() / 1000);
      }
      get expired() {
        return this.expires_in <= 0;
      }
    }
    let held: User | null = null;
    class UserManager {
      getUser = async () => held;
      storeUser = async (user: User) => void (held = user);
      removeUser = async () => void (held = null);
    }
    class Plain {}
    const load = async () =>
      ({ User, UserManager, WebStorageStateStore: Plain, InMemoryWebStorage: Plain }) as never;
    return createCognitoAuth(
      { authority: "https://i.example.test/p", clientId: "c", logoutUrl },
      { apiBase: "", fetchImpl: fetchImpl as unknown as typeof fetch },
      "https://app.example.test",
      load,
    );
  }
  const signedIn = (sub: string, expiresIn: number) => ({
    idToken: jwt(sub),
    accessToken: "first",
    expiresIn,
  });

  it("a page refresh gets new tokens from the platform's session", async () => {
    markActive(15);
    const fetchImpl = vi.fn(async () => answer("s-1", "second"));
    const auth = await setup(fetchImpl);
    expect(await auth.restore()).toBe(true);
    expect(await auth.getAccessToken()).toBe("second");
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/platform/sign-in/refresh");
    expect(init).toMatchObject({ method: "POST", credentials: "same-origin" });
  });

  it("asks nothing when nobody has signed in here, and is signed out when the session is over", async () => {
    localStorage.clear();
    const fetchImpl = vi.fn(async () => json({ error: { code: "signed_out" } }, 401));
    const auth = await setup(fetchImpl);
    expect(await auth.restore()).toBe(false);
    expect(fetchImpl).not.toHaveBeenCalled();
    markActive(15);
    expect(await auth.restore()).toBe(false);
  });

  it("a new sign-in starts its own activity, so an old record cannot end it", async () => {
    localStorage.setItem(ACTIVITY_KEY, JSON.stringify({ at: Date.now() - 3_600_000, minutes: 30 }));
    const auth = await setup(vi.fn());
    await auth.useTokens(signedIn("s-1", 3600));
    const held = readActivity()!;
    expect(held.minutes).toBe(30);
    expect(idleLeft(held)).toBeGreaterThan(0);
  });

  it("reports a platform that cannot be reached instead of signing out", async () => {
    markActive(15);
    const auth = await setup(vi.fn(async () => json({}, 503)));
    await expect(auth.restore()).rejects.toThrow(/could not check/);
  });

  it("renews a token about to expire once for requests made together", async () => {
    const fetchImpl = vi.fn(async () => answer("s-1", "second"));
    const auth = await setup(fetchImpl);
    await auth.useTokens(signedIn("s-1", 30));
    const tokens = await Promise.all([auth.getAccessToken(), auth.getAccessToken()]);
    expect(tokens).toEqual(["second", "second"]);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("uses what is left of the token while offline", async () => {
    const auth = await setup(vi.fn(async () => Promise.reject(new TypeError("offline"))));
    await auth.useTokens(signedIn("s-1", 30));
    expect(await auth.getAccessToken()).toBe("first");
  });

  it("never carries on as someone who signed in in another tab", async () => {
    const auth = await setup(vi.fn(async () => answer("s-2", "theirs")));
    await auth.useTokens(signedIn("s-1", 30));
    expect(await auth.getAccessToken()).toBeNull();
  });

  it("signing out ends the platform's session, even when it cannot be reached", async () => {
    const fetchImpl = vi.fn(async () => Promise.reject(new TypeError("offline")));
    const auth = await setup(fetchImpl, "https://hosted.example.test/logout");
    await auth.useTokens(signedIn("s-1", 3600));
    await auth.signOut();
    // The token tells the platform which session leaves the list of who is signed in (031).
    expect(fetchImpl).toHaveBeenCalledWith(
      "/api/platform/sign-in/end",
      expect.objectContaining({ headers: expect.objectContaining({ Authorization: expect.stringMatching(/^Bearer ./) }) }),
    );
    expect(await auth.getAccessToken()).toBeNull();
  });
});

describe("helpers", () => {
  it("safeReturnTo keeps only same-site paths", () => {
    expect(safeReturnTo("/configuration/companies")).toBe("/configuration/companies");
    expect(safeReturnTo("//evil.example")).toBe("/");
    expect(safeReturnTo("https://evil.example")).toBe("/");
    expect(safeReturnTo(undefined)).toBe("/");
  });

  it("toSession maps licenseType to licenceType and refuses unknown licences", () => {
    const me = makeMe();
    expect(toSession(me)).toEqual({
      userId: me.user.id,
      name: "Test Admin",
      tenantId: me.tenant.id,
      licenceType: "FULL",
      governance: undefined,
      owner: false,
      tenantCode: "T1",
      billing: undefined,
    });
    expect(() => toSession(makeMe({ user: { ...me.user, licenseType: "ADMIN" } }))).toThrow(
      /ADMIN/,
    );
    // 009 T15, T17: governance passes through to remotes unchanged.
    const governance = {
      captureAtStart: "required",
      captureAtCompletion: "off",
      stampPhotos: true,
      galleryPhotoDetails: false,
      accuracyMeters: 25,
      dateFormat: "YYYY-MM-DD",
    } as const;
    expect(toSession(makeMe({ governance })).governance).toEqual(governance);
    // 009 T19: the Owner flag and the renewal state pass through too.
    const billing = {
      expiresAt: "2027-02-01T00:00:00Z",
      paymentState: "ok",
      readOnly: false,
      notice: "Your plan renews on 1 Feb 2027.",
    } as const;
    const owned = toSession(makeMe({ user: { ...me.user, isOwner: true }, billing }));
    expect(owned.owner).toBe(true);
    expect(owned.billing).toEqual(billing);
  });
});
