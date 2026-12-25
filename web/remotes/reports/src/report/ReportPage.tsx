import { Button, ErrorPanel, PageHeader, Spinner, TextField, useToast } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { useReportsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  getReportApiReportsReportsAuditIdGet,
  pdfLinkApiReportsReportsAuditIdPdfGet,
  shareLinkApiReportsReportsAuditIdLinkPost,
} from "../api/generated/reports/sdk.gen";
import type { ReportModel } from "../api/generated/reports/types.gen";
import { useLogoLinks } from "../shared/useLogoLinks";
import { ReportView } from "./ReportView";

/** The report of one submitted audit, with its PDF and a link to share (FR-006-25, 26). */
export function ReportPage({ root }: { root: string }) {
  const auditId = useParams().auditId ?? "";
  const client = useReportsClient();
  const toast = useToast();
  const [model, setModel] = useState<ReportModel | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState<"pdf" | "link" | null>(null);
  const [shared, setShared] = useState<{ url: string; expiresAt: string } | null>(null);
  const logoSrc = useLogoLinks(model);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setModel(null);
    unwrap(getReportApiReportsReportsAuditIdGet({ client, signal: controller.signal, path: { audit_id: auditId } })).then(
      setModel,
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, auditId, attempt]);

  const openPdf = useCallback(async () => {
    setBusy("pdf");
    try {
      const link = await unwrap(pdfLinkApiReportsReportsAuditIdPdfGet({ client, path: { audit_id: auditId } }));
      window.open(link.url, "_blank", "noopener");
    } catch (err) {
      const p = problemOf(err);
      toast.show({
        tone: "error",
        message: p.code === "report_pending" ? "The PDF is still being made. Try again in a moment." : p.message,
      });
    } finally {
      setBusy(null);
    }
  }, [client, auditId, toast]);

  const share = useCallback(async () => {
    setBusy("link");
    try {
      const link = await unwrap(shareLinkApiReportsReportsAuditIdLinkPost({ client, path: { audit_id: auditId } }));
      const url = new URL(link.url, window.location.origin).href;
      setShared({ url, expiresAt: link.expiresAt });
      try {
        await navigator.clipboard.writeText(url);
        toast.show({ tone: "success", message: "Link copied. It works for 7 days." });
      } catch {
        toast.show({ message: "Copy the link below. It works for 7 days." });
      }
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(null);
    }
  }, [client, auditId, toast]);

  if (error) {
    const withdrawn = error.code === "report_withdrawn";
    return (
      <>
        <PageHeader title="Report" />
        <ErrorPanel
          title={withdrawn ? "This report is not available" : "The report could not be loaded"}
          message={
            withdrawn
              ? "The audit was reopened or archived. Its report returns when it is submitted again."
              : error.message
          }
          code={error.code}
          onRetry={withdrawn ? undefined : () => setAttempt((n) => n + 1)}
        />
        <p>
          <Link data-back to={root}>Back to summary reports</Link>
        </p>
      </>
    );
  }
  if (!model) return <Spinner label="Loading the report" />;
  return (
    <>
      <PageHeader
        title={`${model.title} ${model.reportNo}`}
        actions={
          <>
            <Button variant="primary" onClick={openPdf} disabled={busy !== null}>
              {busy === "pdf" ? "Opening PDF" : "Download PDF"}
            </Button>
            <Button onClick={share} disabled={busy !== null}>
              {busy === "link" ? "Making link" : "Share link"}
            </Button>
          </>
        }
      />
      {shared ? (
        <div className="ga-report__share">
          <TextField label="Link to this report (works for 7 days)" value={shared.url} readOnly onFocus={(e) => e.currentTarget.select()} />
        </div>
      ) : null}
      <ReportView model={model} logoSrc={logoSrc} />
    </>
  );
}
