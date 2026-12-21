/**
 * Attach file on the Copilot page (FR-010-08, 09): one PDF (20 MB, 50 pages), one Word file
 * (10 MB) or up to five photos of a paper checklist (JPEG or PNG, 5 MB each). The service checks
 * each file again when the upload form is made and once more by its first bytes before anything
 * is sent to the model. Files go straight to the private uploads store; the service deletes them
 * when the conversion finishes or after 24 hours.
 */
import type { ConvertedOut } from "../api/generated/copilot/types.gen";

const MB = 1024 * 1024;
const PDF = "application/pdf";
const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const LIMITS: Record<string, number> = { [PDF]: 20 * MB, [DOCX]: 10 * MB, "image/jpeg": 5 * MB, "image/png": 5 * MB };
const BY_EXTENSION: Record<string, string> = { pdf: PDF, docx: DOCX, jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png" };
export const MAX_PHOTOS = 5;
export const ACCEPT = [".pdf", ".docx", ".jpg", ".jpeg", ".png", ...Object.keys(LIMITS)].join(",");
export const FILES_RULE = "Attach one PDF (up to 20 MB), one Word file (up to 10 MB) or up to five photos (JPEG or PNG, up to 5 MB each).";

export type Picked = { name: string; type: string; size: number };

export function contentTypeOf(file: Picked): string {
  return file.type in LIMITS ? file.type : (BY_EXTENSION[file.name.split(".").pop()?.toLowerCase() ?? ""] ?? file.type);
}

/** Why the chosen files cannot be converted, or null. */
export function filesProblem(files: Picked[]): string | null {
  if (files.length === 0) return "Choose a file to convert.";
  const types = files.map(contentTypeOf);
  for (const [i, f] of files.entries()) {
    const limit = LIMITS[types[i]!];
    if (!limit) return `${f.name} cannot be converted. ${FILES_RULE}`;
    if (f.size === 0) return `${f.name} is empty.`;
    if (f.size > limit) return `${f.name} is too large. ${FILES_RULE}`;
  }
  const photos = types.every((t) => t.startsWith("image/"));
  if (files.length > 1 && !photos) return `Attach one document at a time. ${FILES_RULE}`;
  if (files.length > MAX_PHOTOS) return `Attach at most ${MAX_PHOTOS} photos.`;
  return null;
}

export type ConvertDeps = {
  start: (files: { fileName: string; contentType: string; size: number }[]) => Promise<{
    id: string;
    uploads: { fileName: string; key: string; upload: Record<string, unknown> }[];
  }>;
  post: (url: string, fields: Record<string, string>, file: Blob, fileName: string) => Promise<void>;
  convert: (conversionId: string) => Promise<ConvertedOut>;
};

/** Uploads the files and returns the draft; the steps report progress through `onStep`. */
export async function convertFiles(deps: ConvertDeps, files: File[], onStep: (step: string) => void): Promise<ConvertedOut> {
  onStep("Checking the files");
  const started = await deps.start(files.map((f) => ({ fileName: f.name, contentType: contentTypeOf(f), size: f.size })));
  for (const [i, upload] of started.uploads.entries()) {
    const file = files[i]!;
    onStep(`Uploading ${file.name}`);
    const form = upload.upload as { url?: unknown; fields?: unknown };
    if (typeof form.url !== "string" || !form.fields || typeof form.fields !== "object") {
      throw new Error("The upload could not be prepared. Try again.");
    }
    await deps.post(form.url, form.fields as Record<string, string>, file, file.name);
  }
  onStep("Converting into a checklist draft");
  return deps.convert(started.id);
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
  if (!res.ok) throw new Error(`${fileName} could not be uploaded. Try again.`);
}
