import type { HostConfig } from "../config";
import type { AuthProvider } from "./types";

export type { AuthProvider, SignInOptions } from "./types";

/**
 * Picks the sign-in at build time. Vite replaces `import.meta.env.VITE_AUTH` with a literal, so in
 * a production build the fake branch is dead code and its module is never bundled.
 */
export async function createAuthProvider(config: HostConfig): Promise<AuthProvider> {
  if (import.meta.env.VITE_AUTH === "fake") {
    const { FakeAuthProvider } = await import("./fake");
    return new FakeAuthProvider(config.fakeIssuerUrl);
  }
  const { createCognitoAuth } = await import("./cognito");
  return createCognitoAuth(config.cognito, { apiBase: config.apiBase });
}
