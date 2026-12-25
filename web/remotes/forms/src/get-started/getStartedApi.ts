import type { FormsClient, PlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  createRequestApiFormsLibraryRequestsPost,
  listRequestsApiFormsLibraryRequestsGet,
  requestFileApiFormsLibraryRequestsRequestIdFileGet,
  uploadUrlApiFormsLibraryRequestsUploadUrlPost,
} from "../api/generated/forms/sdk.gen";
import type { PageRequestOut, RequestIn, RequestOut } from "../api/generated/forms/types.gen";
import {
  getGetStartedApiPlatformTenantGetStartedGet,
  getMeApiPlatformMeGet,
  putGetStartedApiPlatformTenantGetStartedPut,
} from "../api/generated/platform/sdk.gen";
import type { GetStartedIn, GetStartedOut } from "../api/generated/platform/types.gen";

export type { GetStartedIn, GetStartedOut, RequestIn, RequestOut };

/** FR-008-06: at most 10 MB, checked before anything is sent. */
export const MAX_FILE_BYTES = 10 * 1024 * 1024;
export const NOTES_MAX = 2000;

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

/** The file types a request may carry (the service's `request` kind), by file extension. */
const TYPES: Record<string, string> = {
  pdf: "application/pdf",
  doc: "application/msword",
  docx: DOCX,
  xls: "application/vnd.ms-excel",
  xlsx: XLSX,
  csv: "text/csv",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
};

export const ACCEPT = Object.keys(TYPES)
  .map((ext) => `.${ext}`)
  .join(",");

/**
 * The content type to declare for a file, from its extension: browsers report some types
 * differently (a CSV is often `application/vnd.ms-excel` on Windows), and the service checks the
 * first bytes anyway. Null when the extension is not one a request may carry.
 */
export function contentTypeOf(fileName: string): string | null {
  const ext = fileName.split(".").pop()?.toLowerCase() ?? "";
  return fileName.includes(".") ? (TYPES[ext] ?? null) : null;
}

/** Why a file cannot be sent, or null when it can (checked before upload, AC-008-05). */
export function fileProblem(file: File): string | null {
  if (!contentTypeOf(file.name)) return "Choose a PDF, Word, Excel, CSV, JPEG or PNG file.";
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_FILE_BYTES) return "The file must be 10 MB or smaller.";
  return null;
}

/** A short-lived link to the file sent with a request (BR-008-03). */
export const requestFileLink = (client: FormsClient, id: string) =>
  unwrap(requestFileApiFormsLibraryRequestsRequestIdFileGet({ client, path: { request_id: id } }));

export const getGetStarted = (platform: PlatformClient, signal?: AbortSignal) =>
  unwrap(getGetStartedApiPlatformTenantGetStartedGet({ client: platform, signal }));

export const putGetStarted = (platform: PlatformClient, body: GetStartedIn) =>
  unwrap(putGetStartedApiPlatformTenantGetStartedPut({ client: platform, body }));

/** The signed-in user's email, for status emails on a request (plan A4); null when unknown. */
export async function myEmail(platform: PlatformClient): Promise<string | null> {
  try {
    const me = await unwrap(getMeApiPlatformMeGet({ client: platform }));
    return me.user.email ?? null;
  } catch {
    return null;
  }
}

export const listRequests = (client: FormsClient, page: number, size: number, signal?: AbortSignal): Promise<PageRequestOut> =>
  unwrap(listRequestsApiFormsLibraryRequestsGet({ client, signal, query: { page, size } }));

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

export type SendDeps = { post: typeof postForm };

/** Uploads the file, when there is one, then saves the request (FR-008-06, 07). */
export async function sendRequest(
  client: FormsClient,
  body: Omit<RequestIn, "file">,
  file: File | null,
  deps: SendDeps = { post: postForm },
): Promise<RequestOut> {
  let sent: RequestIn["file"] = null;
  if (file) {
    const contentType = contentTypeOf(file.name)!;
    const made = await unwrap(
      uploadUrlApiFormsLibraryRequestsUploadUrlPost({ client, body: { fileName: file.name, contentType, size: file.size } }),
    );
    const upload = made.upload as { url: string; fields: Record<string, string> };
    await deps.post(upload.url, upload.fields, file, file.name);
    sent = { key: made.key, fileName: file.name, contentType, size: file.size };
  }
  return unwrap(createRequestApiFormsLibraryRequestsPost({ client, body: { ...body, file: sent } }));
}
