import { Button, DataTable, EmptyState, ErrorPanel, PageHeader, Status, useToast, type Column } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useMediaClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { listReportsApiMediaReportsGet, reportLinkApiMediaReportsReportIdLinkGet } from "../api/generated/media";
import type { ReportOut, ReportPage } from "../api/generated/media/types.gen";
import { openFile } from "../shared/openFile";
import { fileSize, inZone, VIEWER_ZONE } from "../shared/time";

const SIZE = 20;
/** How often the list is read again while a report is still being made. */
export const REFRESH_MS = 5000;

const STATUS: Record<ReportOut["status"], string> = {
  queued: "Being made",
  ready: "Ready",
  failed: "Failed",
  expired: "Expired",
};

/**
 * The person's own media reports (FR-009-12): status in words, download while ready, and the
 * list refreshes by itself while any report is still being made.
 */
export function ReportsPage({ root }: { root: string }) {
  const client = useMediaClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(SIZE);
  const [data, setData] = useState<ReportPage | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [opening, setOpening] = useState<string | null>(null);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    setLoading(true);
    unwrap(listReportsApiMediaReportsGet({ client, signal: abort.signal, query: { page, pageSize: size } })).then(
      (res) => {
        setData(res);
        setLoading(false);
      },
      (err: unknown) => {
        if (isAbort(err)) return;
        setError(problemOf(err));
        setLoading(false);
      },
    );
    return () => abort.abort();
  }, [client, page, size, attempt]);

  const waiting = data?.items.some((r) => r.status === "queued") ?? false;
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setTimeout(() => setAttempt((n) => n + 1), REFRESH_MS);
    return () => window.clearTimeout(timer);
  }, [waiting, data]);

  async function download(report: ReportOut) {
    setOpening(report.id);
    try {
      const link = await unwrap(reportLinkApiMediaReportsReportIdLinkGet({ client, path: { report_id: report.id } }));
      openFile(link.url);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message || "Could not download the report." });
      setAttempt((n) => n + 1);
    } finally {
      setOpening(null);
    }
  }

  const columns: Column<ReportOut>[] = [
    { key: "title", header: "Title", render: (r) => r.title },
    { key: "items", header: "Items", align: "end", render: (r) => r.itemCount },
    { key: "pages", header: "Pages", align: "end", render: (r) => r.pages ?? "" },
    { key: "size", header: "Size", align: "end", render: (r) => (r.size === null ? "" : fileSize(r.size)) },
    { key: "asked", header: "Requested", render: (r) => inZone(r.createdAt, VIEWER_ZONE) },
    { key: "expires", header: "Kept until", render: (r) => inZone(r.expiresAt, VIEWER_ZONE) },
    {
      key: "status",
      header: "Status",
      render: (r) => (
        <>
          <Status tone={r.status === "failed" ? "bad" : r.status === "ready" ? "ok" : "wait"}>{STATUS[r.status]}</Status>
          {r.status === "failed" && r.error ? <span className="ga-sub">{r.error}</span> : null}
        </>
      ),
    },
  ];

  return (
    <section className="ga-media">
      <PageHeader
        title="Media reports"
        description="PDF reports of media you selected in the gallery. Each is kept for 30 days."
        actions={<Link className="ga-button ga-button--primary" to={root}>Media gallery</Link>}
      />
      {error ? (
        <ErrorPanel title="Could not load media reports" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : (
        <DataTable
          caption="Media reports"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(r) => r.id}
          page={page}
          size={size}
          total={data?.total ?? 0}
          loading={loading && !data}
          onChange={(q) => {
            setPage(q.page);
            setSize(q.size);
          }}
          rowActions={(r) =>
            r.status === "ready" ? (
              <Button size="sm" variant="secondary" loading={opening === r.id} onClick={() => void download(r)} aria-label={`Download ${r.title}`}>
                Download
              </Button>
            ) : null
          }
          emptyState={
            <EmptyState
              title="No media reports yet"
              description={
                <>
                  Select items in the <Link to={root}>media gallery</Link> to make one.
                </>
              }
            />
          }
        />
      )}
    </section>
  );
}
