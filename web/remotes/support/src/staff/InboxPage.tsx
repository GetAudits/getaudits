import { FilterSelect, PageHeader, Status, Switch, type Column } from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { requestsApiPlatformStaffRequestsGet } from "../api/generated/sdk.gen";
import type { StaffRequestRow } from "../api/generated/types.gen";
import { PagedTable, type ListQuery } from "../shared/PagedTable";
import { usePagedList } from "../shared/usePagedList";
import { KINDS, options, StaffState, When } from "../shared/words";

type Group = "open" | "mine" | "unanswered" | "closed";
type Query = ListQuery & { group: Group; kind?: StaffRequestRow["kind"] };
const FIRST: Query = { page: 1, size: 25, search: "", group: "open" };

/** Questions from customers, the most urgent first (FR-027-11). */
export function InboxPage({ root }: { root: string }) {
  const client = usePlatformClient();
  const [counts, setCounts] = useState<{ unanswered: number; mine: number } | null>(null);
  const load = useCallback(
    async (query: Query, signal: AbortSignal) => {
      const page = await unwrap(requestsApiPlatformStaffRequestsGet({ client, signal, query }));
      setCounts({ unanswered: page.unanswered, mine: page.mine });
      return page;
    },
    [client],
  );
  const list = usePagedList<StaffRequestRow, Query>(FIRST, load);
  const with_ = (label: string, n: number | undefined) => (n ? `${label} (${n})` : label);
  const groups: { value: Group; label: string }[] = [
    { value: "open", label: "Open" },
    { value: "unanswered", label: with_("No answer yet", counts?.unanswered) },
    { value: "mine", label: with_("Mine", counts?.mine) },
    { value: "closed", label: "Closed" },
  ];
  const columns: Column<StaffRequestRow>[] = [
    {
      key: "title",
      header: "Request",
      render: (r) => (
        <>
          <Link to={`${root}inbox/${r.customerId}/${r.id}`}>{r.title}</Link> {r.urgent && r.status !== "closed" ? <Status tone="bad">Urgent</Status> : null}
          <span className="sp-sub">
            HR-{r.number}, {r.customerName}
          </span>
        </>
      ),
    },
    { key: "kind", header: "About", render: (r) => KINDS[r.kind] },
    { key: "assignee", header: "With", render: (r) => r.assignee ?? "Nobody yet" },
    { key: "createdAt", header: "Asked", nowrap: true, render: (r) => <When value={r.createdAt} /> },
    { key: "status", header: "Status", render: (r) => <StaffState request={r} /> },
  ];
  return (
    <>
      <PageHeader title="Inbox" description="Questions from customers. Urgent ones come first, then the ones nobody has answered." />
      <PagedTable
        caption="Requests"
        list={list}
        columns={columns}
        rowId={(r) => r.id}
        search="Search by words, customer or HR number"
        filters={
          <>
            <Switch label="Show" options={groups} value={list.query.group} onChange={(group) => list.filter({ group })} />
            <FilterSelect label="About" options={[{ value: "", label: "Anything" }, ...options(KINDS)]} value={list.query.kind ?? ""} onChange={(e) => list.filter({ kind: (e.target.value || undefined) as Query["kind"] })} />
          </>
        }
        empty={{ title: "Nothing here", description: "Every request in this view is dealt with." }}
      />
    </>
  );
}
