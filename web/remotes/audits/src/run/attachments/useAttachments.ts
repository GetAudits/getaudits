/**
 * The run screen's attachments (005 T15; FR-005-12; plan A10, A14): the stored ones from the
 * audit, and files waiting on the device. A new file is kept on the device first, so a photo taken
 * with no signal is not lost, then uploaded one at a time; waiting files go up when the connection
 * returns or the audit is opened again.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { AttachmentOut } from "../../api/generated/audits/types.gen";
import type { FileStore, WaitingFile } from "../store";
import { contentTypeOf, downscale, fileProblem, kindOf, localId, renamed } from "./files";

/** Draws the governance stamp on a photo (009 T15); null when the photo cannot be stamped. */
export type Stamp = (photo: Blob) => Promise<Blob | null>;
import { upload, type UploadDeps, type UploadFailure } from "./uploader";

export type AttachmentsApi = {
  stored: AttachmentOut[];
  waiting: WaitingFile[];
  /** Files for one question, stored then waiting. */
  countFor: (questionId: string) => number;
  photosFor: (questionId: string) => number;
  add: (questionId: string, files: File[]) => Promise<string[]>;
  removeStored: (id: string) => Promise<void>;
  removeWaiting: (id: string) => Promise<void>;
  /** A five minute link to a stored file, or with `original` to the photo as taken (009 T15). */
  link: (id: string, original?: boolean) => Promise<string>;
  /** Waiting files that last failed because the connection was down. */
  offline: boolean;
};

export function useAttachments(
  auditId: string,
  initial: AttachmentOut[],
  files: FileStore | null,
  deps: UploadDeps & { link: (id: string, original?: boolean) => Promise<string> },
  onRefused: (message: string) => void,
  stamp?: Stamp,
): AttachmentsApi {
  const [stored, setStored] = useState<AttachmentOut[]>(initial);
  const [waiting, setWaiting] = useState<WaitingFile[]>([]);
  const [offline, setOffline] = useState(false);
  const running = useRef(false);
  const depsRef = useRef(deps);
  depsRef.current = deps;
  const refusedRef = useRef(onRefused);
  refusedRef.current = onRefused;

  useEffect(() => setStored(initial), [initial]);

  const pump = useCallback(async () => {
    if (!files || running.current) return;
    running.current = true;
    try {
      for (;;) {
        const next = (await files.list(auditId))[0];
        if (!next) break;
        try {
          const out = await upload(depsRef.current, next);
          await files.remove(next.id);
          setWaiting((w) => w.filter((f) => f.id !== next.id));
          setStored((s) => [...s, out]);
          setOffline(false);
        } catch (err) {
          const why = err as UploadFailure;
          if (why.kind === "offline") {
            setOffline(true);
            break;
          }
          await files.remove(next.id);
          setWaiting((w) => w.filter((f) => f.id !== next.id));
          refusedRef.current(`${next.fileName}: ${why.message}`);
        }
      }
    } finally {
      running.current = false;
    }
  }, [auditId, files]);

  useEffect(() => {
    if (!files) return;
    let cancelled = false;
    void files.list(auditId).then((kept) => {
      if (cancelled) return;
      setWaiting(kept);
      void pump();
    });
    const online = () => void pump();
    window.addEventListener("online", online);
    return () => {
      cancelled = true;
      window.removeEventListener("online", online);
    };
  }, [auditId, files, pump]);

  const countFor = useCallback(
    (q: string) => stored.filter((a) => a.questionId === q).length + waiting.filter((w) => w.questionId === q).length,
    [stored, waiting],
  );
  const photosFor = useCallback(
    (q: string) =>
      stored.filter((a) => a.questionId === q && a.kind === "photo").length +
      waiting.filter((w) => w.questionId === q && w.kind === "photo").length,
    [stored, waiting],
  );

  const add = useCallback(
    async (questionId: string, chosen: File[]) => {
      const problems: string[] = [];
      if (!files) return ["Files cannot be added until the audit has loaded."];
      let count = countFor(questionId);
      const added: WaitingFile[] = [];
      for (const file of chosen) {
        const problem = fileProblem(file, count);
        if (problem) {
          problems.push(problem);
          continue;
        }
        const declared = contentTypeOf(file);
        const kind = kindOf(declared) ?? "file";
        let small = await downscale(file, declared);
        let original: WaitingFile["original"];
        if (stamp && kind === "photo") {
          const stamped = await stamp(small.blob);
          if (stamped) {
            original = { blob: file, contentType: declared };
            small = { blob: stamped, contentType: "image/jpeg" };
          } else {
            problems.push(`${file.name} could not be stamped on this device, so it was added without the date and place.`);
          }
        }
        const entry: WaitingFile = {
          id: localId(),
          auditId,
          questionId,
          kind,
          fileName: renamed(file.name, small.contentType),
          contentType: small.contentType,
          blob: small.blob,
          addedAt: new Date().toISOString(),
          ...(original ? { original } : {}),
        };
        await files.put(entry);
        added.push(entry);
        // Show each file as soon as it is ready, so a long batch shows progress.
        setWaiting((w) => [...w, entry]);
        count += 1;
      }
      if (added.length) void pump();
      return problems;
    },
    [auditId, files, countFor, pump, stamp],
  );

  const removeStored = useCallback(async (id: string) => {
    await depsRef.current.remove(id);
    setStored((s) => s.filter((a) => a.id !== id));
  }, []);

  const removeWaiting = useCallback(
    async (id: string) => {
      await files?.remove(id);
      setWaiting((w) => w.filter((f) => f.id !== id));
    },
    [files],
  );

  const links = useRef(new Map<string, Promise<string>>());
  const link = useCallback((id: string, original = false) => {
    const key = original ? `${id}:original` : id;
    let found = links.current.get(key);
    if (!found) {
      found = depsRef.current.link(id, original);
      links.current.set(key, found);
      // Links last five minutes; ask again after four.
      setTimeout(() => links.current.delete(key), 4 * 60 * 1000);
      found.catch(() => links.current.delete(key));
    }
    return found;
  }, []);

  return useMemo(
    () => ({ stored, waiting, countFor, photosFor, add, removeStored, removeWaiting, link, offline }),
    [stored, waiting, countFor, photosFor, add, removeStored, removeWaiting, link, offline],
  );
}
