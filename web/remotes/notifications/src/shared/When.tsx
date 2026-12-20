import { DateTimeText } from "@getaudits/ui-kit";

/** The viewer's own time zone: notification times belong to no single location. */
export const VIEWER_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

export function When({ value }: { value: string }) {
  return <DateTimeText value={value} timeZone={VIEWER_ZONE} />;
}
