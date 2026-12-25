import { useHost } from "@getaudits/host-contract";
import { Button, DataTable, EmptyState, ErrorPanel, FilterBar, FilterSelect, PageHeader, SearchBox, Status, Switch, useToast, type Column, type StatusTone, type TableQuery } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { listDeliveriesApiNotificationsDeliveriesGet } from "../api/generated/notifications/sdk.gen";
import type { DeliveryOut, ListDeliveriesApiNotificationsDeliveriesGetData, PageDeliveryOut } from "../api/generated/notifications/types.gen";
import { PAGE_SIZES } from "../shared/ArchivableList";
import { downloadFrom, queryOf } from "../shared/download";
import { CHANNEL_LABEL, FEATURE_LABEL } from "../shared/labels";
import { When } from "../shared/When";

type Query = NonNullable<ListDeliveriesApiNotificationsDeliveriesGetData["query"]>;
type Filters = { feature: string; channel: string; status: string; period: string; search: string };
const INITIAL: Filters = { feature: "", channel: "", status: "", period: "30", search: "" };

const STATUS_LABEL: Record<string, string> = { sent: "Sent", delivered: "Delivered", bounced: "Bounced", failed: "Failed", skipped: "Skipped" };
const STATUS_TONE: Record<string, StatusTone> = { sent: "ok", delivered: "ok", bounced: "bad", failed: "bad" };
const STATUSES = [{ value: "", label: "All" }, ...Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label }))];
const options = (labels: Record<string, string>, all: string) => [{ value: "", label: all }, ...Object.entries(labels).map(([value, label]) => ({ value, label }))];

/** The query the list and the CSV export share; only set values are sent. */
const PERIODS = [
  { value: "7", label: "Last 7 days" },
  { value: "30", label: "Last 30 days" },
  { value: "90", label: "Last 90 days" },
];

export function deliveryQuery(f: Filters): Record<string, string> {
  const out: Record<string, string> = { period: f.period };
  if (f.feature) out.feature = f.feature;
  if (f.channel) out.channel = f.channel;
  if (f.status) out.status = f.status;
  if (f.search.trim()) out.search = f.search.trim();
  return out;
}

/** Every notification sent, filtered and searchable, with CSV export (FR-006-37). */
export function DeliveriesPage() {
  const client = useNotificationsClient();
  const { apiClient } = useHost();
  const toast = useToast();
  const [filters, setFilters] = useState<Filters>(INITIAL);
  const [page, setPage] = useState({ page: 1, size: 25 });
  const [data, setData] = useState<PageDeliveryOut | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setLoading(true);
    const query: Query = {
      feature: (filters.feature || null) as Query["feature"],
      channel: (filters.channel || null) as Query["channel"],
      status: (filters.status || null) as Query["status"],
      period: Number(filters.period),
      search: filters.search.trim() || null,
      page: page.page,
      size: page.size,
    };
    unwrap(listDeliveriesApiNotificationsDeliveriesGet({ client, signal: controller.signal, query })).then(
      (res) => {
        setData(res);
        setLoading(false);
      },
      (err: unknown) => {
        if (!isAbort(err)) {
          setError(problemOf(err));
          setLoading(false);
        }
      },
    );
    return () => controller.abort();
  }, [client, filters, page, attempt]);

  function change(patch: Partial<Filters>) {
    setFilters((f) => ({ ...f, ...patch }));
    setPage((p) => ({ ...p, page: 1 }));
  }

  async function exportCsv() {
    setExporting(true);
    try {
      await downloadFrom(apiClient, `/api/notifications/deliveries/export${queryOf(deliveryQuery(filters))}`, "delivery-log.csv");
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setExporting(false);
    }
  }

  const active = [filters.feature, filters.channel, filters.status, filters.period !== "30" ? filters.period : ""].filter(Boolean).length;
  const columns: Column<DeliveryOut>[] = [
    {
      key: "name",
      header: "Notification",
      render: (d) => (
        <>
          {d.name}
          <span className="ga-sub">{FEATURE_LABEL[d.feature] ?? d.feature}</span>
        </>
      ),
    },
    { key: "recipient", header: "To", render: (d) => (d.recipientName ? `${d.recipientName}, ${d.recipient}` : d.recipient) },
    { key: "channel", header: "Channel", render: (d) => CHANNEL_LABEL[d.channel] ?? d.channel },
    { key: "time", header: "Sent", nowrap: true, render: (d) => <When value={d.createdAt} /> },
    {
      key: "status",
      header: "Status",
      render: (d) => (
        <>
          <Status tone={STATUS_TONE[d.status]}>{STATUS_LABEL[d.status] ?? d.status}</Status>
          {d.reason ? <span className="ga-sub">{d.reason}</span> : null}
        </>
      ),
    },
  ];

  const featureOptions = options(FEATURE_LABEL, "All features");
  const channelOptions = options(CHANNEL_LABEL, "All channels");
  return (
    <>
      <PageHeader
        title="Delivery log"
        description="Every message sent, and whether it arrived."
        actions={
          <Button variant="secondary" loading={exporting} onClick={() => void exportCsv()}>
            Export CSV
          </Button>
        }
      />
      <FilterBar
        activeCount={active}
        onClear={() => change({ feature: "", channel: "", status: "", period: "30" })}
        search={<SearchBox label="Search the delivery log" placeholder="Recipient or notification" onSearch={(search) => change({ search })} />}
        resultCount={data?.total}
        resultLabel={(n) => `${n} ${n === 1 ? "delivery" : "deliveries"}`}
      >
        <Switch label="Status" options={STATUSES} value={filters.status} onChange={(status) => change({ status })} />
        <FilterSelect id="deliveries-feature" label="Feature" options={featureOptions} value={filters.feature} onChange={(e) => change({ feature: e.target.value })} />
        <FilterSelect id="deliveries-channel" label="Channel" options={channelOptions} value={filters.channel} onChange={(e) => change({ channel: e.target.value })} />
        <FilterSelect
          id="deliveries-period"
          label="Period"
          options={PERIODS}
          value={filters.period}
          onChange={(e) => change({ period: e.target.value })}
        />
      </FilterBar>
      {error ? (
        <ErrorPanel title="Could not load the delivery log" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : (
        <DataTable
          caption="Delivery log"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(d) => d.id}
          page={page.page}
          size={page.size}
          total={data?.total ?? 0}
          sizeOptions={PAGE_SIZES}
          onChange={(t: TableQuery) => setPage({ page: t.page, size: t.size })}
          loading={loading}
          emptyState={<EmptyState title={filters.search || active ? "Nothing matches these filters" : "Nothing sent in this period"} />}
        />
      )}
    </>
  );
}
