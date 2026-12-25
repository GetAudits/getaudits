import { PageHeader, type Column } from "@getaudits/ui-kit";
import { useCallback } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { staffLogApiPlatformStaffLogGet } from "../api/generated/sdk.gen";
import type { StaffLogRow } from "../api/generated/types.gen";
import { PagedTable, type ListQuery } from "../shared/PagedTable";
import { usePagedList } from "../shared/usePagedList";
import { When } from "../shared/words";

const DID: Record<string, string> = {
  note: "Added a note",
  plan: "Set the plan",
  trial: "Added trial days",
  lookup: "Looked up a person",
  invite: "Sent an invite again",
  request: "Changed a request",
  answer: "Answered a request",
  announcement: "Saved an announcement",
  team: "Changed staff access",
};

export const did = (action: string) => DID[action] ?? action;

/** A short log on another page. */
export function LogList({ items, empty }: { items: StaffLogRow[]; empty: string }) {
  if (!items.length) return <p className="ga-hint">{empty}</p>;
  return (
    <ul className="sp-rows">
      {items.map((l) => (
        <li key={l.id}>
          <div>
            <strong>{did(l.action)}</strong>
            {l.detail ? <span className="sp-sub">{l.detail}</span> : null}
          </div>
          <span className="sp-sub">
            {l.person}, <When value={l.at} />
          </span>
        </li>
      ))}
    </ul>
  );
}

const FIRST: ListQuery = { page: 1, size: 25, search: "" };

/** Everything staff did. Nobody can edit it (FR-027-07). */
export function LogPage({ root }: { root: string }) {
  const client = usePlatformClient();
  const load = useCallback((query: ListQuery, signal: AbortSignal) => unwrap(staffLogApiPlatformStaffLogGet({ client, signal, query })), [client]);
  const list = usePagedList<StaffLogRow, ListQuery>(FIRST, load);
  const columns: Column<StaffLogRow>[] = [
    {
      key: "action",
      header: "What",
      render: (l) => (
        <>
          <strong>{did(l.action)}</strong>
          {l.detail ? <span className="sp-sub">{l.detail}</span> : null}
        </>
      ),
    },
    { key: "person", header: "Who" },
    { key: "customerName", header: "Organisation", render: (l) => (l.customerId ? <Link to={`${root}customers/${l.customerId}`}>{l.customerName}</Link> : "") },
    { key: "at", header: "When", nowrap: true, render: (l) => <When value={l.at} /> },
  ];
  return (
    <>
      <PageHeader title="Staff log" description="What our staff did. It cannot be edited, and customers see their own part in their audit trail." />
      <PagedTable caption="Staff log" list={list} columns={columns} rowId={(l) => l.id} search="Search by person, customer or words" empty={{ title: "Nothing yet" }} />
    </>
  );
}
