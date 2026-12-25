import { DataTable, EmptyState, ErrorPanel, PageHeader, Status, type Column } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { channelsApiNotificationsChannelsGet } from "../api/generated/notifications/sdk.gen";
import type { ChannelOut } from "../api/generated/notifications/types.gen";
import { CHANNEL_LABEL } from "../shared/labels";

const NOTE: Record<string, string> = {
  in_app: "Always on: notifications appear in GetAudits.",
  email: "On when an email sender is set up for this environment.",
};

/** Email and in-app: whether each is on and how many notifications use it (FR-006-38). */
export function ChannelsPage() {
  const client = useNotificationsClient();
  const [items, setItems] = useState<ChannelOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(channelsApiNotificationsChannelsGet({ client, signal: controller.signal })).then(
      (res) => setItems(res.items),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, attempt]);

  const columns: Column<ChannelOut>[] = [
    { key: "channel", header: "Channel", render: (c) => (
        <>
          {CHANNEL_LABEL[c.channel] ?? c.channel}
          <span className="ga-sub">{NOTE[c.channel]}</span>
        </>
      ) },
    { key: "count", header: "Used by", render: (c) => `${c.notifications} ${c.notifications === 1 ? "notification" : "notifications"}` },
    { key: "status", header: "Status", render: (c) => <Status tone={c.enabled ? "ok" : "quiet"}>{c.enabled ? "On" : "Not set up"}</Status> },
  ];

  return (
    <>
      <PageHeader title="Channels" description="How notifications reach people." />
      {error ? (
        <ErrorPanel title="Could not load the channels" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : (
        <DataTable
          caption="Channels"
          columns={columns}
          rows={items ?? []}
          getRowId={(c) => c.channel}
          page={1}
          size={Math.max(items?.length ?? 0, 1)}
          total={items?.length ?? 0}
          onChange={() => undefined}
          loading={items === null}
          emptyState={<EmptyState title="No channels" />}
        />
      )}
    </>
  );
}
