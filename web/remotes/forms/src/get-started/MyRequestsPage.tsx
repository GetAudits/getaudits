import { DateTimeText, EmptyState, ErrorPanel, PageHeader, Pagination } from "@getaudits/ui-kit";
import { useCallback } from "react";
import { Link } from "react-router";
import { useFormsClient } from "../api/client";
import { LOCAL_ZONE } from "../library/format";
import { usePagedList, type PagedQuery } from "../shared/usePagedList";
import { listRequests, type RequestOut } from "./getStartedApi";

const INITIAL: PagedQuery = { page: 1, size: 24 };

/** The tenant's template and build requests with their status and support's reply (FR-008-06). */
export function MyRequestsPage({ getStartedPath }: { getStartedPath: string }) {
  const client = useFormsClient();
  const load = useCallback((q: PagedQuery, signal: AbortSignal) => listRequests(client, q.page, q.size, signal), [client]);
  const { query, data, loading, error, reload, setPage } = usePagedList<RequestOut, PagedQuery>(INITIAL, load);
  const rows = data?.items ?? [];
  return (
    <>
      <p>
        <Link to={getStartedPath}>Back to get started</Link>
      </p>
      <PageHeader title="My requests" description="Templates you asked for and checklists you sent us to build." />
      {error ? (
        <ErrorPanel title="Could not load your requests" message={error.message} onRetry={reload} />
      ) : !loading && rows.length === 0 ? (
        <EmptyState title="No requests yet" description="Use Build it for me or Request a template on the get started page." />
      ) : (
        <>
          <table className="ga-table" aria-busy={loading}>
            <caption className="ga-visually-hidden">My requests</caption>
            <thead>
              <tr>
                <th scope="col">Reference</th>
                <th scope="col">Request</th>
                <th scope="col">Sent</th>
                <th scope="col">Status</th>
                <th scope="col">Reply</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{r.reference}</th>
                  <td>
                    {r.kind === "build" ? `Build it for me${r.fileName ? `: ${r.fileName}` : ""}` : `Template: ${r.name ?? ""}`}
                    <div className="ga-forms-card__meta">{r.notes}</div>
                  </td>
                  <td>
                    <DateTimeText value={r.createdAt} timeZone={LOCAL_ZONE} />
                  </td>
                  <td>{r.statusLabel}</td>
                  <td>{r.reply ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination
            page={query.page}
            size={query.size}
            total={data?.total ?? 0}
            sizeOptions={[12, 24, 48]}
            label="Request pages"
            disabled={loading}
            onChange={setPage}
          />
        </>
      )}
    </>
  );
}
