import { DateTimeText } from "@getaudits/ui-kit";

/**
 * Approval and workflow times are not tied to one location, so they show in the viewer's own
 * time zone, as the notifications and configuration modules show theirs.
 */
export const VIEWER_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

export function When({ value }: { value: string }) {
  return <DateTimeText value={value} timeZone={VIEWER_ZONE} />;
}
