import {
  Button,
  DataTable,
  EmptyState,
  ErrorPanel,
  PageHeader,
  SearchBox,
  Status,
  useToast,
  type Column,
  type StatusTone,
  type TableQuery,
} from "@getaudits/ui-kit";
import { useCallback, useMemo, useState } from "react";
import { Link } from "react-router";
import { decideExtension } from "../action/actionApi";
import { ReasonDialog } from "../action/ReasonDialog";
import { useActionsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { PAGE_SIZES } from "../list/actionsApi";
import { Tabs } from "@getaudits/ui-kit";
import { timeText } from "../shared/timeText";
import { usePagedList } from "../shared/usePagedList";
import {
  EXTENSION_STATUS,
  INITIAL_REVIEW,
  listRequests,
  REVIEW_TABS,
  type ExtensionOut,
  type ReviewQuery,
} from "./extensionsApi";

type Deciding = { request: ExtensionOut; verb: "approve" | "reject" };

const STATUS_TONE: Record<string, StatusTone> = { pending: "wait", approved: "ok", rejected: "bad" };

/**
 * Extension review (FR-006-12, 13): requests in scope by tab, with search. Approve and Reject
 * show only where the service says the caller may decide; an action has at most one pending
 * request, so a decided row stays as it is.
 */
export function ExtensionsPage({ root }: { root: string }) {
  const client = useActionsClient();
  const toast = useToast();
  const load = useCallback((q: ReviewQuery, signal: AbortSignal) => listRequests(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(INITIAL_REVIEW, load);
  const [deciding, setDeciding] = useState<Deciding | null>(null);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<string | undefined>();
  const counts = (data as { counts?: Record<string, number> } | null)?.counts;

  async function decide(note: string) {
    if (!deciding) return;
    const { request, verb } = deciding;
    setBusy(true);
    setRefusal(undefined);
    try {
      const calls = decideExtension(client, request.id);
      await (verb === "approve" ? calls.approve(note) : calls.reject(note));
      toast.show({
        tone: "success",
        message: verb === "approve" ? `New due date approved for ${request.actionNumber}` : `Request refused for ${request.actionNumber}`,
      });
      setDeciding(null);
      reload();
    } catch (err) {
      setRefusal(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  }

  const columns = useMemo<Column<ExtensionOut>[]>(
    () => [
      { key: "action", header: "Action", render: (e) => <Link to={`${root}${e.actionId}`}>{e.actionNumber}</Link> },
      { key: "title", header: "Title", render: (e) => e.actionTitle },
      { key: "location", header: "Location", render: (e) => e.locationName },
      { key: "requestedBy", header: "Requested by", render: (e) => e.requestedByName },
      { key: "dueAt", header: "Current due", render: (e) => timeText(e.dueAt, e.timeZone ?? "UTC") },
      { key: "requestedDueAt", header: "Requested due", render: (e) => timeText(e.requestedDueAt, e.timeZone ?? "UTC") },
      { key: "reason", header: "Reason", render: (e) => e.reason },
      {
        key: "status",
        header: "Status",
        render: (e) => (
          <>
            <Status tone={STATUS_TONE[e.status]}>{EXTENSION_STATUS[e.status]}</Status>
            {e.decidedByName || e.decisionNote ? (
              <span className="ga-sub">
                {e.decidedByName ? `By ${e.decidedByName}` : ""}
                {e.decidedByName && e.decisionNote ? ": " : ""}
                {e.decisionNote}
              </span>
            ) : null}
          </>
        ),
      },
    ],
    [root],
  );

  function onTable(t: TableQuery) {
    setPage(t.page, t.size);
  }

  return (
    <>
      <PageHeader title="Extension requests" description="People asking for more time to finish an action." />
      <Tabs
        label="Extension requests"
        idPrefix="extensions"
        tabs={REVIEW_TABS.map((t) => ({ ...t, count: counts?.[t.key] }))}
        value={query.tab}
        onChange={(tab) => filter({ tab })}
      />
      <div id="extensions-panel" role="tabpanel" aria-labelledby={`extensions-tab-${query.tab}`}>
        <SearchBox
          label="Search requests"
          placeholder="Action number, title, assignee or reason"
          onSearch={(search) => filter({ search })}
        />
        {error ? (
          <ErrorPanel title="Could not load extension requests" message={error.message} code={error.code} onRetry={reload} />
        ) : (
          <DataTable
            caption="Extension requests"
            columns={columns}
            rows={data?.items ?? []}
            getRowId={(e) => e.id}
            page={query.page}
            size={query.size}
            total={data?.total ?? 0}
            sizeOptions={PAGE_SIZES}
            onChange={onTable}
            loading={loading}
            emptyState={<EmptyState title={query.search ? "No requests match the search" : "No requests here"} />}
            inlineActions
            rowActions={(e) =>
              e.canDecide ? (
                <>
                  <Button
                    size="sm"
                    aria-label={`Approve ${e.actionNumber}`}
                    onClick={() => {
                      setRefusal(undefined);
                      setDeciding({ request: e, verb: "approve" });
                    }}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-label={`Refuse ${e.actionNumber}`}
                    onClick={() => {
                      setRefusal(undefined);
                      setDeciding({ request: e, verb: "reject" });
                    }}
                  >
                    Refuse
                  </Button>
                </>
              ) : null
            }
          />
        )}
      </div>
      {deciding ? (
        <ReasonDialog
          open
          title={deciding.verb === "approve" ? `Approve the new due date for ${deciding.request.actionNumber}` : `Refuse the request for ${deciding.request.actionNumber}`}
          label={deciding.verb === "approve" ? "Note (optional)" : "Why is it refused?"}
          confirmLabel={deciding.verb === "approve" ? "Approve" : "Refuse"}
          required={deciding.verb === "reject"}
          min={3}
          max={1000}
          busy={busy}
          error={refusal}
          tone={deciding.verb === "approve" ? "primary" : "danger"}
          onSubmit={(note) => void decide(note)}
          onClose={() => setDeciding(null)}
        />
      ) : null}
    </>
  );
}
