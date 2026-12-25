import { PageHeader, Switch, type Column } from "@getaudits/ui-kit";
import { useCallback } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { customersApiPlatformStaffCustomersGet } from "../api/generated/sdk.gen";
import type { StaffCustomerRow } from "../api/generated/types.gen";
import { PagedTable, type ListQuery } from "../shared/PagedTable";
import { usePagedList } from "../shared/usePagedList";
import { day, Health, lastActive } from "../shared/words";
import { PRIVACY } from "./privacy";

type Group = "all" | "paying" | "trial" | "attention";
type Query = ListQuery & { group: Group };
const FIRST: Query = { page: 1, size: 25, search: "", group: "all" };
const GROUPS: { value: Group; label: string }[] = [
  { value: "all", label: "All" },
  { value: "paying", label: "Paying" },
  { value: "trial", label: "On trial" },
  { value: "attention", label: "To look at" },
];

export const planText = (c: Pick<StaffCustomerRow, "plan" | "expiresAt">) => (c.plan ? `${c.plan}${c.expiresAt ? `, to ${day(c.expiresAt)}` : ""}` : "No plan");
export const licenceText = (used: number, limit: number | null) => (limit === null ? `${used}, no limit` : `${used} of ${limit}`);

/** Every organisation on GetAudits (FR-027-08). */
export function CustomersPage({ root }: { root: string }) {
  const client = usePlatformClient();
  const load = useCallback((query: Query, signal: AbortSignal) => unwrap(customersApiPlatformStaffCustomersGet({ client, signal, query })), [client]);
  const list = usePagedList<StaffCustomerRow, Query>(FIRST, load);
  const columns: Column<StaffCustomerRow>[] = [
    {
      key: "name",
      header: "Organisation",
      render: (c) => (
        <>
          <Link to={`${root}customers/${c.id}`}>{c.name}</Link>
          <span className="sp-sub">{c.code}</span>
        </>
      ),
    },
    { key: "plan", header: "Plan", render: planText },
    { key: "people", header: "People", align: "end", nowrap: true, render: (c) => licenceText(c.people, c.licences) },
    { key: "lastActiveAt", header: "Last used", nowrap: true, render: (c) => lastActive(c.lastActiveAt) },
    { key: "openRequests", header: "Open requests", align: "end" },
    { key: "health", header: "Health", render: (c) => <Health value={c.health} /> },
  ];
  return (
    <>
      <PageHeader title="Customers" description="Every organisation on GetAudits." />
      <PagedTable
        caption="Customers"
        list={list}
        columns={columns}
        rowId={(c) => c.id}
        search="Search by name or code"
        filters={<Switch label="Show" options={GROUPS} value={list.query.group} onChange={(group) => list.filter({ group })} />}
        empty={{ title: "No organisations here" }}
      />
      <p className="ga-hint">{PRIVACY}</p>
    </>
  );
}
