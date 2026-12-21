import { useEffect, useState } from "react";
import { useMediaClient } from "../api/client";
import { unwrap } from "../api/errors";
import { itemLinkApiMediaItemsItemIdLinkGet } from "../api/generated/media";
import type { MediaItem } from "../api/generated/media/types.gen";

export const KIND_LABEL: Record<MediaItem["kind"], string> = {
  photo: "Photo",
  video: "Video",
  document: "Document",
};

/**
 * A photo's picture from a short-lived link the media service gets from the owning service; a
 * video or document shows its kind in words. If the link fails the kind is shown instead.
 */
export function Thumb({ item }: { item: Pick<MediaItem, "id" | "kind" | "fileName" | "questionText"> }) {
  const client = useMediaClient();
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (item.kind !== "photo") return;
    const abort = new AbortController();
    unwrap(itemLinkApiMediaItemsItemIdLinkGet({ client, signal: abort.signal, path: { item_id: item.id } })).then(
      (link) => setUrl(link.url),
      () => setUrl(null),
    );
    return () => abort.abort();
  }, [client, item.id, item.kind]);
  if (item.kind === "photo" && url) {
    return <img className="ga-media-thumb" src={url} alt={item.questionText ? `Photo for ${item.questionText}` : item.fileName} loading="lazy" />;
  }
  return (
    <div className="ga-media-thumb" aria-hidden="true">
      {KIND_LABEL[item.kind]}
    </div>
  );
}
