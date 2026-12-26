import type { LookOut } from "../api/generated/joining/types.gen";

export const STAFF_ROLES = { support: "Support", support_lead: "Support lead", product_owner: "Product owner" } as const;
export type StaffRole = keyof typeof STAFF_ROLES;

/** The words for a role: staff roles arrive as codes, a company's roles by their own name. */
export const roleWords = (kind: LookOut["kind"], role: string | null | undefined): string =>
  kind === "company" ? "Owner" : kind === "staff" ? (STAFF_ROLES[role as StaffRole] ?? "Staff") : (role ?? "");

/** "Alfama", "Alfama and Kingsway", "Alfama, Kingsway and 3 more". */
export function placesWords(names: string[] | undefined): string {
  if (!names?.length) return "Every location";
  if (names.length <= 2) return names.join(" and ");
  return `${names[0]}, ${names[1]} and ${names.length - 2} more`;
}

export const whereWords = (kind: LookOut["kind"], names?: string[]): string => (kind === "staff" ? "Staff pages" : placesWords(names));

export const personName = (first?: string | null, last?: string | null): string => [first, last].filter(Boolean).join(" ").trim();

export const plural = (n: number, one: string, many = `${one}s`): string => `${n} ${n === 1 ? one : many}`;
