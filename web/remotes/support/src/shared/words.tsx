import { DateTimeText, formatDate, Status, type StatusTone } from "@getaudits/ui-kit";
import type { AnnouncementOut, HelpRequestOut, StaffCustomerRow, StaffMemberOut, StaffRequestRow } from "../api/generated/types.gen";

/** The viewer's own time zone: these times belong to no location. */
export const ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

export const When = ({ value }: { value: string }) => <DateTimeText value={value} timeZone={ZONE} />;
export const day = (value: string) => formatDate(value, undefined, ZONE);

export const KINDS: Record<HelpRequestOut["kind"], string> = {
  how_to: "How to do something",
  fault: "Something is not working",
  billing: "Plan or payment",
  account: "My account",
  idea: "An idea",
};

export const ROLES: Record<StaffMemberOut["role"], string> = {
  support: "Support",
  support_lead: "Support lead",
  product_owner: "Product owner",
};

export const AUDIENCES: Record<AnnouncementOut["audience"], string> = {
  everyone: "Everyone",
  owners: "Owners",
  trials: "Organisations on a trial",
};

export const NEWS: Record<AnnouncementOut["kind"], string> = { new: "What is new", planned: "Planned work", problem: "Problem" };

export const options = <K extends string>(names: Record<K, string>) =>
  (Object.entries(names) as [K, string][]).map(([value, label]) => ({ value, label }));

/** A request's state as the person who asked reads it. */
export function MyState({ status }: { status: HelpRequestOut["status"] }) {
  if (status === "closed") return <Status>Closed</Status>;
  return status === "waiting" ? <Status tone="ok">Answered</Status> : <Status tone="run">With us</Status>;
}

/** The same state as staff read it. */
export function StaffState({ request }: { request: Pick<StaffRequestRow, "status"> & { answeredAt?: string | null } }) {
  if (request.status === "closed") return <Status>Closed</Status>;
  if (request.status === "waiting") return <Status tone="wait">Waiting for them</Status>;
  return request.answeredAt === null ? <Status tone="bad">No answer yet</Status> : <Status tone="run">Open</Status>;
}

const HEALTH: Record<StaffCustomerRow["health"], [StatusTone, string]> = {
  healthy: ["ok", "Healthy"],
  at_risk: ["bad", "At risk"],
  payment: ["bad", "Payment failed"],
  trial: ["run", "On trial"],
  trial_quiet: ["wait", "Trial, quiet"],
  trial_ended: ["quiet", "Trial ended"],
};

export function Health({ value }: { value: StaffCustomerRow["health"] }) {
  const [tone, label] = HEALTH[value];
  return <Status tone={tone}>{label}</Status>;
}

export const lastActive = (value: string | null | undefined) => (value ? day(value) : "Never");
