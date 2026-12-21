import { Button, ConfirmDialog, Dialog } from "@getaudits/ui-kit";
import { useEffect, useId, useState } from "react";
import type { AttachmentOut } from "../../api/generated/audits/types.gen";
import type { WaitingFile } from "../store";
import { FILE_ACCEPT, MAX_PER_QUESTION, PHOTO_ACCEPT } from "./files";
import type { AttachmentsApi } from "./useAttachments";

type Viewing = { name: string; kind: "photo" | "file"; url: string; originalUrl?: string };

function useObjectUrl(blob: Blob | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!blob || typeof URL.createObjectURL !== "function") return;
    const made = URL.createObjectURL(blob);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [blob]);
  return url;
}

function StoredItem({
  item,
  api,
  readOnly,
  onView,
  onRemove,
}: {
  item: AttachmentOut;
  api: AttachmentsApi;
  readOnly: boolean;
  onView: (v: Viewing) => void;
  onRemove: (item: AttachmentOut) => void;
}) {
  const [thumb, setThumb] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (item.kind !== "photo") return;
    let live = true;
    api.link(item.id).then(
      (u) => live && setThumb(u),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [api, item.id, item.kind]);
  const open = async () => {
    // The original is a second link: when only it fails, the photo still opens without it.
    const [main, original] = await Promise.allSettled([api.link(item.id), item.hasOriginal ? api.link(item.id, true) : Promise.resolve(undefined)]);
    if (main.status === "rejected") {
      setFailed(true);
      return;
    }
    setFailed(false);
    const originalUrl = original.status === "fulfilled" ? original.value : undefined;
    onView({ name: item.fileName, kind: item.kind, url: main.value, ...(originalUrl ? { originalUrl } : {}) });
  };
  return (
    <li className="ga-audits-attachment">
      <button type="button" className="ga-audits-attachment__open" onClick={() => void open()}>
        {item.kind === "photo" && thumb ? <img src={thumb} alt="" className="ga-audits-attachment__thumb" /> : null}
        <span>{`Open ${item.fileName}`}</span>
      </button>
      {failed ? <span className="ga-audits-question__need">Could not load this file.</span> : null}
      {!readOnly ? (
        <Button variant="secondary" onClick={() => onRemove(item)}>
          {`Remove ${item.fileName}`}
        </Button>
      ) : null}
    </li>
  );
}

function WaitingItem({ item, readOnly, onRemove }: { item: WaitingFile; readOnly: boolean; onRemove: (item: WaitingFile) => void }) {
  const url = useObjectUrl(item.kind === "photo" ? item.blob : null);
  return (
    <li className="ga-audits-attachment">
      {url ? <img src={url} alt="" className="ga-audits-attachment__thumb" /> : null}
      <span>{item.fileName}</span>
      <span className="ga-audits-attachment__state">Waiting to upload</span>
      {!readOnly ? (
        <Button variant="secondary" onClick={() => onRemove(item)}>
          {`Remove ${item.fileName}`}
        </Button>
      ) : null}
    </li>
  );
}

/** One question's photos and files: add from the camera or files, view, remove (FR-005-12). */
export function Attachments({ questionId, label, api, readOnly }: { questionId: string; label: string; api: AttachmentsApi; readOnly: boolean }) {
  const id = useId();
  const [problems, setProblems] = useState<string[]>([]);
  const [viewing, setViewing] = useState<Viewing | null>(null);
  const [removing, setRemoving] = useState<{ kind: "stored" | "waiting"; id: string; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const stored = api.stored.filter((a) => a.questionId === questionId);
  const waiting = api.waiting.filter((w) => w.questionId === questionId);
  const full = api.countFor(questionId) >= MAX_PER_QUESTION;

  const choose = async (list: FileList | null, input: HTMLInputElement) => {
    const chosen = list ? Array.from(list) : [];
    input.value = "";
    if (chosen.length) setProblems(await api.add(questionId, chosen));
  };

  return (
    <div className="ga-audits-attachments">
      {stored.length || waiting.length ? (
        <ul aria-label={`Attachments for ${label}`} className="ga-audits-attachments__list">
          {stored.map((a) => (
            <StoredItem
              key={a.id}
              item={a}
              api={api}
              readOnly={readOnly}
              onView={setViewing}
              onRemove={(item) => setRemoving({ kind: "stored", id: item.id, name: item.fileName })}
            />
          ))}
          {waiting.map((w) => (
            <WaitingItem key={w.id} item={w} readOnly={readOnly} onRemove={(item) => setRemoving({ kind: "waiting", id: item.id, name: item.fileName })} />
          ))}
        </ul>
      ) : null}
      {!readOnly && !full ? (
        <div className="ga-audits-attachments__add">
          {/* Each input comes before its label, so the label can show the input's focus ring. */}
          <input
            id={`${id}-photo`}
            type="file"
            accept={PHOTO_ACCEPT}
            capture="environment"
            className="ga-visually-hidden"
            onChange={(e) => void choose(e.target.files, e.target)}
          />
          <label htmlFor={`${id}-photo`} className="ga-audits-attachments__pick">
            Take photo
          </label>
          <input
            id={`${id}-file`}
            type="file"
            multiple
            accept={FILE_ACCEPT}
            className="ga-visually-hidden"
            onChange={(e) => void choose(e.target.files, e.target)}
          />
          <label htmlFor={`${id}-file`} className="ga-audits-attachments__pick">
            Add file
          </label>
        </div>
      ) : null}
      {full && !readOnly ? <p className="ga-audits-question__hint">{`This question holds the most attachments allowed (${MAX_PER_QUESTION}).`}</p> : null}
      {problems.length ? (
        <ul role="alert" className="ga-audits-attachments__problems">
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      ) : null}
      <Dialog open={viewing !== null} title={viewing?.name ?? ""} onClose={() => setViewing(null)} size="lg">
        {viewing?.kind === "photo" ? <img src={viewing.url} alt={viewing.name} className="ga-audits-attachment__large" /> : null}
        {viewing ? (
          <p>
            <a href={viewing.url} target="_blank" rel="noreferrer noopener">
              {viewing.kind === "photo" ? "Open full size" : `Download ${viewing.name}`}
            </a>
          </p>
        ) : null}
        {viewing?.originalUrl ? (
          <p>
            <a href={viewing.originalUrl} target="_blank" rel="noreferrer noopener">
              Open the photo as taken, before the stamp
            </a>
          </p>
        ) : null}
      </Dialog>
      <ConfirmDialog
        open={removing !== null}
        title="Remove attachment"
        message={removing ? `Remove ${removing.name} from this question?` : ""}
        confirmLabel="Remove"
        tone="danger"
        busy={busy}
        onCancel={() => setRemoving(null)}
        onConfirm={async () => {
          if (!removing) return;
          setBusy(true);
          try {
            if (removing.kind === "stored") await api.removeStored(removing.id);
            else await api.removeWaiting(removing.id);
            setRemoving(null);
          } catch {
            setProblems([`${removing.name} could not be removed. Try again.`]);
            setRemoving(null);
          } finally {
            setBusy(false);
          }
        }}
      />
    </div>
  );
}
