/**
 * Create with AI and Convert document talk to the copilot service through the host (010 T11),
 * like every other call: the host adds the token and the access grant, and the remote never
 * reads either. The service checks AI is on, the person's access and the allowance again.
 */
import { useHost } from "@getaudits/host-contract";
import { useMemo } from "react";
import { HOST_ORIGIN, hostFetch } from "../api/client";
import { unwrap } from "../api/errors";
import { createClient, type Client as CopilotClient } from "../api/generated/copilot/client";
import {
  convertApiCopilotConversionsConversionIdDraftPost,
  createDraftApiCopilotDraftsPost,
  startConversionApiCopilotConversionsPost,
} from "../api/generated/copilot/sdk.gen";
import type { ConvertedOut, ConvertIn, DraftIn, DraftOut } from "../api/generated/copilot/types.gen";
import { postForm } from "../get-started/getStartedApi";

export type { CopilotClient, ConvertedOut, DraftIn, DraftOut };
export type Scoring = NonNullable<DraftIn["scoring"]>;
export type Industry = NonNullable<DraftIn["industry"]>;

export const LABEL = "AI draft. Check it before you rely on it.";

export const SCORING_OPTIONS: { value: Scoring; label: string }[] = [
  { value: "pass_fail", label: "Pass, fail and N/A" },
  { value: "graded", label: "Graded 1 to 5" },
  { value: "none", label: "No scoring" },
];

export function useCopilotClient(): CopilotClient {
  const { apiClient } = useHost();
  return useMemo(() => createClient({ baseUrl: HOST_ORIGIN, fetch: hostFetch(apiClient, "/api/copilot/") }), [apiClient]);
}

export const createDraft = (client: CopilotClient, body: DraftIn, signal?: AbortSignal) =>
  unwrap(createDraftApiCopilotDraftsPost({ client, body, signal }));

const MB = 1024 * 1024;
const PDF = "application/pdf";
const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const LIMITS: Record<string, number> = { [PDF]: 20 * MB, [DOCX]: 10 * MB, "image/jpeg": 5 * MB, "image/png": 5 * MB };
const BY_EXTENSION: Record<string, string> = { pdf: PDF, docx: DOCX, jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png" };
export const MAX_PHOTOS = 5;
export const ACCEPT = ".pdf,.docx,.jpg,.jpeg,.png";
export const FILES_RULE = "One PDF (up to 20 MB and 50 pages), one Word file (.docx, up to 10 MB) or up to five photos (JPEG or PNG, up to 5 MB each).";

function contentTypeOf(file: { name: string; type: string }): string {
  return file.type in LIMITS ? file.type : (BY_EXTENSION[file.name.split(".").pop()?.toLowerCase() ?? ""] ?? file.type);
}

/** Why the chosen files cannot be converted, or null (FR-010-08: checked before upload). */
export function filesProblem(files: { name: string; type: string; size: number }[]): string | null {
  if (files.length === 0) return "Choose a file to convert.";
  const types = files.map(contentTypeOf);
  for (const [i, f] of files.entries()) {
    const limit = LIMITS[types[i]!];
    if (!limit) return `${f.name} cannot be converted. ${FILES_RULE}`;
    if (f.size === 0) return `${f.name} is empty.`;
    if (f.size > limit) return `${f.name} is too large. ${FILES_RULE}`;
  }
  if (files.length > 1 && !types.every((t) => t.startsWith("image/"))) return `Choose one document at a time. ${FILES_RULE}`;
  if (files.length > MAX_PHOTOS) return `Choose at most ${MAX_PHOTOS} photos.`;
  return null;
}

/**
 * Uploads the files straight to the private store, then asks for the draft; `onStep` reports
 * each step for the status line. The service deletes the files when the conversion is done or
 * after a day, and never attaches them to the checklist (FR-010-09).
 */
export async function convertFiles(
  client: CopilotClient,
  files: File[],
  options: Pick<ConvertIn, "scoring" | "industry">,
  onStep: (step: string) => void,
  signal?: AbortSignal,
): Promise<ConvertedOut> {
  onStep("Checking the files");
  const started = await unwrap(
    startConversionApiCopilotConversionsPost({
      client,
      body: { files: files.map((f) => ({ fileName: f.name, contentType: contentTypeOf(f), size: f.size })) },
      signal,
    }),
  );
  for (const [i, upload] of started.uploads.entries()) {
    const file = files[i]!;
    signal?.throwIfAborted();
    onStep(`Uploading ${file.name}`);
    const form = upload.upload as { url?: unknown; fields?: unknown };
    if (typeof form.url !== "string" || !form.fields || typeof form.fields !== "object") {
      throw new Error("The upload could not be prepared. Try again.");
    }
    await postForm(form.url, form.fields as Record<string, string>, file, file.name);
  }
  signal?.throwIfAborted();
  onStep("Converting into a checklist draft. This can take a minute.");
  return unwrap(
    convertApiCopilotConversionsConversionIdDraftPost({ client, path: { conversion_id: started.id }, body: options, signal }),
  );
}
