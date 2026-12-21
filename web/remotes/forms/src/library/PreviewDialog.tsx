import { Button, Dialog, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useFormsClient } from "../api/client";
import { problemOf, type ApiProblem } from "../api/errors";
import { ChecklistContent, type Content } from "../shared/ChecklistContent";
import { getDraft, type ChecklistOut } from "./checklistsApi";
import { countsText } from "./format";

/** The latest content of a checklist, read-only, with its version and counts (FR-003-06). */
export function PreviewDialog({ checklist, onClose }: { checklist: ChecklistOut; onClose: () => void }) {
  const client = useFormsClient();
  const [content, setContent] = useState<Content | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    getDraft(client, checklist.id, abort.signal)
      .then((d) => setContent(d.content as unknown as Content))
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(problemOf(err));
      });
    return () => abort.abort();
  }, [client, checklist.id, attempt]);

  const version = checklist.publishedVersion ? `Version ${checklist.publishedVersion}` : "Not published yet";
  return (
    <Dialog
      open
      title={`Preview: ${checklist.name}`}
      description={`${version}. ${countsText(checklist)}.`}
      onClose={onClose}
      size="lg"
      footer={<Button onClick={onClose}>Close</Button>}
    >
      {checklist.aiDrafted ? (
        <p className="ga-forms-ai-label">
          <strong>AI draft.</strong> Check it before you rely on it.
        </p>
      ) : null}
      {error ? (
        <ErrorPanel title="Could not load the checklist" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
      ) : content ? (
        <ChecklistContent content={content} />
      ) : (
        <Spinner label="Loading checklist" />
      )}
    </Dialog>
  );
}
