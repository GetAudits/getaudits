/**
 * Evidence files (FR-006-09): photos (JPEG, PNG, WebP, HEIC) and PDF files up to 10 MB, at most
 * 50 items per action, as the actions service enforces. Sending one: ask the service for an
 * upload form, post the file to the store it names, then ask the service to check it. A failure
 * part way removes the half-made record, so a retry starts clean.
 */
import type { EvidenceCreated, EvidenceOut } from "./actionApi";

export const MAX_SIZE = 10 * 1024 * 1024;
export const MAX_PER_ACTION = 50;

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"];
const FILE_TYPES = ["application/pdf"];

export const PHOTO_ACCEPT = PHOTO_TYPES.join(",");
export const FILE_ACCEPT = FILE_TYPES.join(",");

const BY_EXTENSION: Record<string, string> = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
  heic: "image/heic",
  heif: "image/heic",
  pdf: "application/pdf",
};

export function contentTypeOf(file: { name: string; type: string }): string {
  const type = file.type || BY_EXTENSION[file.name.split(".").pop()?.toLowerCase() ?? ""] || "";
  return type === "image/heif" ? "image/heic" : type;
}

export function kindOf(contentType: string): "photo" | "file" | null {
  if (PHOTO_TYPES.includes(contentType)) return "photo";
  if (FILE_TYPES.includes(contentType)) return "file";
  return null;
}

/** Why a file cannot be added, or null. `count` is how much evidence the action holds. */
export function fileProblem(file: { name: string; type: string; size: number }, count: number): string | null {
  if (!kindOf(contentTypeOf(file))) return `${file.name}: only photos (JPEG, PNG, WebP, HEIC) and PDF files can be added.`;
  if (file.size === 0) return `${file.name} is empty.`;
  if (file.size > MAX_SIZE) return `${file.name} is larger than 10 MB.`;
  if (count >= MAX_PER_ACTION) return `An action can hold at most ${MAX_PER_ACTION} items of evidence.`;
  return null;
}

export type UploadDeps = {
  add: (body: { kind: "photo" | "file"; fileName: string; contentType: string; size: number }) => Promise<EvidenceCreated>;
  post: (url: string, fields: Record<string, string>, file: Blob, fileName: string) => Promise<void>;
  complete: (id: string) => Promise<EvidenceOut>;
  remove: (id: string) => Promise<unknown>;
};

export async function uploadEvidence(deps: UploadDeps, file: File): Promise<EvidenceOut> {
  const contentType = contentTypeOf(file);
  const kind = kindOf(contentType);
  if (!kind) throw new Error(`${file.name}: only photos and PDF files can be added.`);
  const created = await deps.add({ kind, fileName: file.name, contentType, size: file.size });
  if (!created.upload) return created.evidence;
  try {
    await deps.post(created.upload.url, created.upload.fields, file, file.name);
    return await deps.complete(created.evidence.id);
  } catch (err) {
    await deps.remove(created.evidence.id).catch(() => undefined);
    throw err;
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
    throw new Error("Could not reach the file store. Check your connection and try again.");
  }
  if (!res.ok) throw new Error("The file store did not accept the file.");
}
