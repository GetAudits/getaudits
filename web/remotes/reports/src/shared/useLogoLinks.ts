import { useEffect, useState } from "react";
import { useReportsClient } from "../api/client";
import { unwrap } from "../api/errors";
import { logoLinkApiReportsLogosLogoIdLinkGet } from "../api/generated/reports/sdk.gen";
import type { ReportModel } from "../api/generated/reports/types.gen";

/**
 * Short-lived links to the logos a report shows, fetched once per logo. A logo that cannot be
 * fetched is left out, as in the PDF.
 */
export function useLogoLinks(model: Pick<ReportModel, "logos"> | null): (logoId: string) => string | null {
  const client = useReportsClient();
  const [links, setLinks] = useState<Record<string, string>>({});
  const ids = model
    ? [model.logos.primary?.logoId, model.logos.secondary?.logoId].filter((x): x is string => !!x)
    : [];
  const key = ids.join(",");
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    for (const id of key.split(",")) {
      unwrap(logoLinkApiReportsLogosLogoIdLinkGet({ client, signal: controller.signal, path: { logo_id: id } })).then(
        (link) => setLinks((prev) => ({ ...prev, [id]: link.url })),
        () => undefined,
      );
    }
    return () => controller.abort();
  }, [client, key]);
  return (logoId) => links[logoId] ?? null;
}
