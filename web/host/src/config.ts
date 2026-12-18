/** Build-time settings, from `VITE_*` variables. No region or account values are built in. */
export type HostConfig = {
  /** Origin of the API; empty means same origin (CloudFront routes `/api/*`). */
  apiBase: string;
  fakeIssuerUrl: string;
  cognito: {
    /** Issuer URL of the Cognito user pool. */
    authority: string;
    clientId: string;
    /** Hosted UI logout endpoint (Cognito has no standard end-session endpoint). */
    logoutUrl: string;
  };
};

export function readConfig(env: Record<string, string | undefined> = import.meta.env): HostConfig {
  return {
    apiBase: (env.VITE_API_BASE ?? "").replace(/\/$/, ""),
    fakeIssuerUrl: env.VITE_FAKE_ISSUER_URL ?? "http://localhost:8099",
    cognito: {
      authority: env.VITE_COGNITO_AUTHORITY ?? "",
      clientId: env.VITE_COGNITO_CLIENT_ID ?? "",
      logoutUrl: env.VITE_COGNITO_LOGOUT_URL ?? "",
    },
  };
}
