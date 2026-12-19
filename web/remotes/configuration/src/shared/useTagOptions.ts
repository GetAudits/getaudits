import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { tagLabelsApiPlatformTagLabelsGet } from "../api/generated/sdk.gen";

export type TagOptions = { options: string[]; hint?: string };

/**
 * Labels a record can be tagged with, from the tag catalogue (FR-002-35). Until they load, or if
 * they cannot, nothing can be added, so a record never gets a tag outside the catalogue.
 */
export function useTagOptions(): TagOptions {
  const client = usePlatformClient();
  const [state, setState] = useState<TagOptions>({ options: [], hint: "Loading tags" });
  useEffect(() => {
    const abort = new AbortController();
    unwrap(tagLabelsApiPlatformTagLabelsGet({ client, signal: abort.signal }))
      .then((options) => setState({ options }))
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setState({ options: [], hint: `Tags could not be loaded: ${problemOf(err).message}` });
      });
    return () => abort.abort();
  }, [client]);
  return state;
}
