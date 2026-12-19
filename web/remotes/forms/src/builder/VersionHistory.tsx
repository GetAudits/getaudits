import { Button, ConfirmDialog, DateTimeText, Dialog, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import type { FormsClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import {
  getVersionApiFormsChecklistsChecklistIdVersionsNumberGet,
  listVersionsApiFormsChecklistsChecklistIdVersionsGet,
} from "../api/generated/forms/sdk.gen";
import type { VersionContentOut, VersionOut } from "../api/generated/forms/types.gen";
import { LOCAL_ZONE } from "../library/format";
import type { Content } from "./model";
import { Preview } from "./Preview";

type Props = {
  client: FormsClient;
  checklistId: string;
  /** Whether "Start a draft from this version" is offered (edit access, not archived). */
  editable: boolean;
  onClose: () => void;
  /** Replace the draft with a version's content; resolves when done. */
  onStartDraft: (number: number) => Promise<void>;
};

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** Published versions with publisher and time; preview any, or start a draft from one (FR-003-34). */
export function VersionHistory({ client, checklistId, editable, onClose, onStartDraft }: Props) {
  const [versions, setVersions] = useState<VersionOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [preview, setPreview] = useState<VersionContentOut | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(listVersionsApiFormsChecklistsChecklistIdVersionsGet({ client, signal: controller.signal, path: { checklist_id: checklistId } }))
      .then((list) => setVersions([...list].sort((a, b) => b.number - a.number)))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setError(problemOf(err).message);
      });
    return () => controller.abort();
  }, [client, checklistId, tries]);

  const open = async (number: number) => {
    setPreviewError(null);
    try {
      setPreview(await unwrap(getVersionApiFormsChecklistsChecklistIdVersionsNumberGet({ client, path: { checklist_id: checklistId, number } })));
    } catch (err) {
      setPreviewError(problemOf(err).message);
    }
  };

  if (preview) {
    return (
      <Dialog
        open
        size="lg"
        title={`Version ${preview.number}`}
        onClose={onClose}
        footer={
          <div className="ga-actions">
            <Button onClick={() => setPreview(null)}>Back to versions</Button>
            <Button onClick={onClose}>Close</Button>
          </div>
        }
      >
        <Preview content={preview.content as unknown as Content} />
      </Dialog>
    );
  }

  return (
    <>
      <Dialog open={confirm === null} size="lg" title="Version history" onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
        {error ? (
          <ErrorPanel title="Versions could not be loaded" message={error} onRetry={() => setTries((n) => n + 1)} />
        ) : !versions ? (
          <Spinner label="Loading versions" />
        ) : versions.length === 0 ? (
          <p>No published versions yet.</p>
        ) : (
          <ul className="ga-builder__versions" aria-label="Published versions">
            {versions.map((v) => (
              <li key={v.id} className="ga-builder__version">
                <div>
                  <p className="ga-builder__question-text">{`Version ${v.number}`}</p>
                  <p className="ga-forms-card__meta">
                    {`Published by ${v.publishedByName}, `}
                    <DateTimeText value={v.publishedAt} timeZone={LOCAL_ZONE} />
                  </p>
                  <p className="ga-forms-card__meta">
                    {`${plural(v.questionCount, "question", "questions")}, ${plural(v.sectionCount, "section", "sections")}, maximum score ${v.maxScore}`}
                  </p>
                </div>
                <div className="ga-actions">
                  <Button size="sm" onClick={() => void open(v.number)} aria-label={`Preview version ${v.number}`}>
                    Preview
                  </Button>
                  {editable && (
                    <Button size="sm" onClick={() => setConfirm(v.number)} aria-label={`Start a draft from version ${v.number}`}>
                      Start a draft from it
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
        {previewError && <p role="alert">{previewError}</p>}
      </Dialog>
      <ConfirmDialog
        open={confirm !== null}
        title="Replace the draft?"
        message={`The current draft will be replaced by version ${confirm ?? ""}. Published versions do not change.`}
        confirmLabel="Replace draft"
        busy={busy}
        onCancel={() => setConfirm(null)}
        onConfirm={async () => {
          if (confirm === null) return;
          setBusy(true);
          try {
            await onStartDraft(confirm);
            onClose();
          } finally {
            setBusy(false);
            setConfirm(null);
          }
        }}
      />
    </>
  );
}
