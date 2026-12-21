/**
 * Sends one waiting file (005 T15; plan A10): ask the service for an upload form, post the file
 * to the store it names (S3, or the local file store in development), then ask the service to
 * check it. A stamped photo sends its original to a second form (009 T15). A failure part way removes the half-made record, so a retry starts clean and the
 * question's limit of 20 is not used up by records with no file.
 */
import type { AttachmentCreated, AttachmentOut } from "../../api/generated/audits/types.gen";
import type { WaitingFile } from "../store";

export type UploadFailure =
  /** The connection is down; keep the file and try again later. */
  | { kind: "offline" }
  /** The service refused the file; drop it and tell the user why. */
  | { kind: "refused"; message: string };

export type UploadDeps = {
  add: (
    auditId: string,
    body: {
      questionId: string;
      kind: "photo" | "file";
      fileName: string;
      contentType: string;
      size: number;
      original?: { contentType: string; size: number };
    },
  ) => Promise<AttachmentCreated>;
  /** Posts the form to the store; resolves when the store accepted it. */
  post: (url: string, fields: Record<string, string>, file: Blob, fileName: string) => Promise<void>;
  complete: (attachmentId: string) => Promise<AttachmentOut>;
  remove: (attachmentId: string) => Promise<unknown>;
};

/** Throw this from a dependency to mark a network failure rather than a refusal. */
export const OFFLINE: UploadFailure = { kind: "offline" };

function failure(err: unknown): UploadFailure {
  if (err && typeof err === "object" && "kind" in err) return err as UploadFailure;
  return { kind: "refused", message: err instanceof Error ? err.message : "The file could not be uploaded." };
}

export async function upload(deps: UploadDeps, file: WaitingFile): Promise<AttachmentOut> {
  let created: AttachmentCreated;
  try {
    created = await deps.add(file.auditId, {
      questionId: file.questionId,
      kind: file.kind,
      fileName: file.fileName,
      contentType: file.contentType,
      size: file.blob.size,
      ...(file.original ? { original: { contentType: file.original.contentType, size: file.original.blob.size } } : {}),
    });
  } catch (err) {
    throw failure(err);
  }
  try {
    await deps.post(created.upload.url, created.upload.fields, file.blob, file.fileName);
    if (file.original) {
      if (!created.originalUpload) throw { kind: "refused", message: "The original photo could not be kept." } satisfies UploadFailure;
      await deps.post(created.originalUpload.url, created.originalUpload.fields, file.original.blob, `original-${file.fileName}`);
    }
    return await deps.complete(created.attachment.id);
  } catch (err) {
    const why = failure(err);
    // Best effort: when offline this fails too, and the record waits to be cleaned up.
    await deps.remove(created.attachment.id).catch(() => undefined);
    throw why;
  }
}

/** The browser's form post to the store; the fields go first and the file last. */
export async function postForm(url: string, fields: Record<string, string>, file: Blob, fileName: string): Promise<void> {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  form.append("file", file, fileName);
  let res: Response;
  try {
    res = await fetch(url, { method: "POST", body: form });
  } catch {
    throw OFFLINE;
  }
  if (!res.ok) throw { kind: "refused", message: "The file store did not accept the file." } satisfies UploadFailure;
}
