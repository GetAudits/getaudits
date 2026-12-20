import type { FormsClient, ReportsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { publishedApiFormsPublishedGet } from "../api/generated/forms/sdk.gen";
import {
  archiveLogoApiReportsLogosLogoIdArchivePost,
  completeLogoApiReportsLogosLogoIdCompletePost,
  createLogoApiReportsLogosPost,
  getSettingsApiReportsSettingsGet,
  getChecklistSettingsApiReportsSettingsChecklistsChecklistIdGet,
  listChecklistSettingsApiReportsSettingsChecklistsGet,
  listLogosApiReportsLogosGet,
  previewApiReportsSettingsPreviewPost,
  putChecklistSettingsApiReportsSettingsChecklistsChecklistIdPut,
  putSettingsApiReportsSettingsPut,
  removeChecklistSettingsApiReportsSettingsChecklistsChecklistIdRemovePost,
} from "../api/generated/reports/sdk.gen";
import type { LogoOut, ReportModel, ReportSettingsIn, SettingsOut } from "../api/generated/reports/types.gen";

export type Named = { id: string; name: string };

export function getSettings(client: ReportsClient, checklistId: string | null, signal?: AbortSignal): Promise<SettingsOut> {
  return checklistId
    ? unwrap(getChecklistSettingsApiReportsSettingsChecklistsChecklistIdGet({ client, signal, path: { checklist_id: checklistId } }))
    : unwrap(getSettingsApiReportsSettingsGet({ client, signal }));
}

export function saveSettings(client: ReportsClient, checklistId: string | null, body: ReportSettingsIn): Promise<SettingsOut> {
  return checklistId
    ? unwrap(putChecklistSettingsApiReportsSettingsChecklistsChecklistIdPut({ client, path: { checklist_id: checklistId }, body }))
    : unwrap(putSettingsApiReportsSettingsPut({ client, body }));
}

export function removeChecklistSettings(client: ReportsClient, checklistId: string): Promise<SettingsOut> {
  return unwrap(removeChecklistSettingsApiReportsSettingsChecklistsChecklistIdRemovePost({ client, path: { checklist_id: checklistId } }));
}

export async function checklistOverrides(client: ReportsClient, signal?: AbortSignal): Promise<SettingsOut[]> {
  return (await unwrap(listChecklistSettingsApiReportsSettingsChecklistsGet({ client, signal }))).items;
}

export function preview(client: ReportsClient, body: ReportSettingsIn, signal?: AbortSignal): Promise<ReportModel> {
  return unwrap(previewApiReportsSettingsPreviewPost({ client, signal, body }));
}

export async function listLogos(client: ReportsClient, signal?: AbortSignal): Promise<LogoOut[]> {
  return (await unwrap(listLogosApiReportsLogosGet({ client, signal }))).items;
}

export function archiveLogo(client: ReportsClient, logoId: string): Promise<LogoOut> {
  return unwrap(archiveLogoApiReportsLogosLogoIdArchivePost({ client, path: { logo_id: logoId } }));
}

export const LOGO_TYPES = ["image/png", "image/jpeg"] as const;
export const LOGO_MAX = 1024 * 1024;

/** Upload a logo: ask for a form, post the file to the store, then ask the service to check it. */
export async function uploadLogo(client: ReportsClient, file: File): Promise<LogoOut> {
  const created = await unwrap(
    createLogoApiReportsLogosPost({
      client,
      body: { fileName: file.name, contentType: file.type as (typeof LOGO_TYPES)[number], size: file.size },
    }),
  );
  const form = new FormData();
  for (const [k, v] of Object.entries(created.upload.fields)) form.append(k, v);
  form.append("file", file, file.name);
  const res = await fetch(created.upload.url, { method: "POST", body: form });
  if (!res.ok) throw new Error("The file store did not accept the file.");
  return unwrap(completeLogoApiReportsLogosLogoIdCompletePost({ client, path: { logo_id: created.logo.id } }));
}

const PAGE = 100;
const MAX_PAGES = 20;

/** Published checklists by name, or null when the caller may not list checklists. */
export async function publishedChecklists(forms: FormsClient, signal?: AbortSignal): Promise<Named[] | null> {
  const out: Named[] = [];
  try {
    for (let page = 1; page <= MAX_PAGES; page += 1) {
      const res = await unwrap(publishedApiFormsPublishedGet({ client: forms, signal, query: { page, size: PAGE } }));
      out.push(...res.items.map((c) => ({ id: c.checklistId, name: c.name })));
      if (out.length >= res.total || res.items.length < PAGE) break;
    }
    return out;
  } catch (err) {
    if (isAbort(err)) throw err;
    if (problemOf(err).status === 403) return null;
    throw err;
  }
}
