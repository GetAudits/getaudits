import { useMemo } from "react";
import { createApiClient } from "../api/client";
import { useSession } from "../session/SessionProvider";

/** The platform calls of My account. */
export function useApi() {
  const { auth, apiBase, fetchImpl } = useSession();
  return useMemo(
    () =>
      createApiClient({
        baseUrl: apiBase,
        getToken: () => auth.getAccessToken(),
        getCompanyId: () => null,
        fetchImpl,
      }),
    [auth, apiBase, fetchImpl],
  );
}

export function post(api: ReturnType<typeof useApi>, path: string, body?: unknown) {
  return api.fetch(path, {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}
