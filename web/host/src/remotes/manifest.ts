import { validateRemotesManifest, type RemotesManifest } from "@getaudits/host-contract";

export class ManifestError extends Error {
  constructor(
    message: string,
    readonly problems: string[] = [],
  ) {
    super(message);
    this.name = "ManifestError";
  }
}

/**
 * Fetch and check `/remotes.json`. Never cached by the browser, so a release or a rollback takes
 * effect on the next page load (FR-001-18).
 */
export async function fetchRemotesManifest(
  fetchImpl: typeof fetch = (...args) => fetch(...args),
  url = "/remotes.json",
): Promise<RemotesManifest> {
  const res = await fetchImpl(url, { cache: "no-store" });
  if (!res.ok) throw new ManifestError(`Module list could not be loaded (${res.status})`);
  let data: unknown;
  try {
    data = await res.json();
  } catch {
    throw new ManifestError("Module list is not valid JSON");
  }
  const result = validateRemotesManifest(data);
  if (!result.ok) throw new ManifestError("Module list is not valid", result.errors);
  return result.manifest;
}
