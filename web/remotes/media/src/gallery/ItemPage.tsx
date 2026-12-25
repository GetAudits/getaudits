import { formatDate, EmptyState, ErrorPanel, PageHeader, Spinner, Status } from "@getaudits/ui-kit";
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { useMediaClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { getItemApiMediaItemsItemIdGet, itemLinkApiMediaItemsItemIdLinkGet } from "../api/generated/media";
import type { MediaDetail } from "../api/generated/media/types.gen";
import { useLookups } from "../shared/lookups";
import { KIND_LABEL } from "../shared/Thumb";
import { fileSize, inZone } from "../shared/time";
import { ACTION_STATUSES } from "./query";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </>
  );
}

/** The record the file belongs to, in its own module: the audit or the action. */
function recordLink(item: MediaDetail): { to: string; label: string } {
  if (item.source === "audit") {
    return { to: `/audits/${item.recordId}`, label: item.reportNo ? `Open audit ${item.reportNo}` : "Open the audit" };
  }
  return { to: `/actions/${item.recordId}`, label: item.recordTitle ? `Open action ${item.recordTitle}` : "Open the action" };
}

/**
 * One file at full size with its question, answer, comment and where it came from (FR-009-11).
 * The file comes through a 5 minute link from the owning service.
 */
export function ItemPage({ root, itemId }: { root: string; itemId: string }) {
  const client = useMediaClient();
  const lookups = useLookups();
  const [item, setItem] = useState<MediaDetail | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [linkProblem, setLinkProblem] = useState<ApiProblem | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    setLinkProblem(null);
    unwrap(getItemApiMediaItemsItemIdGet({ client, signal: abort.signal, path: { item_id: itemId } })).then(setItem, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    unwrap(itemLinkApiMediaItemsItemIdLinkGet({ client, signal: abort.signal, path: { item_id: itemId } })).then(
      (link) => setUrl(link.url),
      (err: unknown) => {
        if (!isAbort(err)) setLinkProblem(problemOf(err));
      },
    );
    return () => abort.abort();
  }, [client, itemId, attempt]);

  const back = <Link data-back to={root}>Back to the media gallery</Link>;
  if (error) {
    if (error.status === 404) {
      return <EmptyState title="File not found" description="It was removed, or it is outside your access." action={back} />;
    }
    return <ErrorPanel title="Could not load this file" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />;
  }
  if (!item) return <Spinner label="Loading file" />;

  const zone = item.timeZone;
  const record = recordLink(item);
  const status = ACTION_STATUSES.find((s) => s.value === item.actionStatus)?.label;
  let view: ReactNode;
  if (linkProblem) {
    view = (
      <ErrorPanel title="Could not open the file" message={linkProblem.message} code={linkProblem.code} onRetry={() => setAttempt((n) => n + 1)} />
    );
  } else if (!url) {
    view = <Spinner label="Opening file" />;
  } else if (item.kind === "photo") {
    view = <img className="ga-media-view" src={url} alt={item.questionText ? `Photo for ${item.questionText}` : item.fileName} />;
  } else if (item.kind === "video") {
    view = (
      <video className="ga-media-view" src={url} controls preload="metadata">
        <track kind="captions" />
        Your browser cannot play this video. Use Download instead.
      </video>
    );
  } else {
    view = <p>Documents open in their own program. Use Download to open it.</p>;
  }

  return (
    <section className="ga-media">
      <PageHeader
        title={item.fileName}
        description={`${KIND_LABEL[item.kind]}, ${fileSize(item.size)}`}
        actions={
          <>
            {back}
            {url ? (
              <a className="ga-button ga-button--secondary ga-button--md" href={url} download={item.fileName} rel="noopener">
                Download
              </a>
            ) : null}
          </>
        }
      />
      <div className="ga-media-detail">
        <div>{view}</div>
        <dl className="ga-media-facts">
          <Row label="From">
            <Link to={record.to}>{record.label}</Link>
          </Row>
          {item.questionText ? <Row label="Question">{item.questionText}</Row> : null}
          {item.answer ? <Row label="Answer">{item.answer}</Row> : null}
          <Row label="Result">{item.failed ? <Status tone="bad">Failed question</Status> : "Not failed"}</Row>
          {item.comment ? <Row label="Comment">{item.comment}</Row> : null}
          {item.percentage !== null ? <Row label="Score">{`${item.percentage}%`}</Row> : null}
          {status ? <Row label="Action status">{status}</Row> : null}
          <Row label="Company">{item.companyName ?? "None"}</Row>
          <Row label="Location">{item.locationName ?? "None"}</Row>
          <Row label="Checklist">{item.checklistName ?? "None"}</Row>
          {item.departmentIds.length > 0 ? <Row label="Departments">{item.departmentIds.map(lookups.department).join(", ")}</Row> : null}
          {item.tagIds.length > 0 ? <Row label="Question tags">{item.tagIds.map(lookups.tag).join(", ")}</Row> : null}
          <Row label="Captured or uploaded by">{item.capturedByName ?? "Unknown"}</Row>
          <Row label="Captured">{inZone(item.capturedAt, zone)}</Row>
          {item.auditorName ? <Row label="Auditor">{item.auditorName}</Row> : null}
          {item.auditDate ? <Row label="Audit date">{formatDate(item.auditDate)}</Row> : null}
          {item.submittedAt ? <Row label="Submitted">{inZone(item.submittedAt, zone)}</Row> : null}
        </dl>
      </div>
    </section>
  );
}
