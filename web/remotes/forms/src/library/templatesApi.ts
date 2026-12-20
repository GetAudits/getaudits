import type { FormsClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  getTemplateApiFormsLibraryTemplatesTemplateIdGet,
  listIndustriesApiFormsLibraryIndustriesGet,
  listTemplatesApiFormsLibraryTemplatesGet,
  sampleReportApiFormsLibraryTemplatesTemplateIdSampleReportGet,
  useTemplateApiFormsLibraryTemplatesTemplateIdUsePost,
} from "../api/generated/forms/sdk.gen";
import type {
  ChecklistIn,
  IndustryOut,
  PageTemplateCard,
  SampleReportOut,
  TemplateCard,
  TemplateOut,
} from "../api/generated/forms/types.gen";

export type { IndustryOut, SampleReportOut, TemplateCard, TemplateOut };

/** FR-008-14: shown on the card and in the preview of a template that names a standard. */
export const STANDARD_NOTE =
  "A starting point based on common practice. It is not an official checklist of that standard and does not show compliance.";

export type TemplateQuery = { page: number; size: number; search: string; industry: string };

export const DEFAULT_TEMPLATE_QUERY: TemplateQuery = { page: 1, size: 24, search: "", industry: "" };

export function listTemplates(client: FormsClient, q: TemplateQuery, signal?: AbortSignal): Promise<PageTemplateCard> {
  return unwrap(
    listTemplatesApiFormsLibraryTemplatesGet({
      client,
      signal,
      query: { page: q.page, size: q.size, search: q.search || undefined, industry: q.industry || undefined },
    }),
  );
}

export const listIndustries = (client: FormsClient, signal?: AbortSignal) =>
  unwrap(listIndustriesApiFormsLibraryIndustriesGet({ client, signal }));

export const getTemplate = (client: FormsClient, id: string, signal?: AbortSignal) =>
  unwrap(getTemplateApiFormsLibraryTemplatesTemplateIdGet({ client, signal, path: { template_id: id } }));

export const getSampleReport = (client: FormsClient, id: string, signal?: AbortSignal) =>
  unwrap(sampleReportApiFormsLibraryTemplatesTemplateIdSampleReportGet({ client, signal, path: { template_id: id } }));

export const useTemplate = (client: FormsClient, id: string, body: ChecklistIn) =>
  unwrap(useTemplateApiFormsLibraryTemplatesTemplateIdUsePost({ client, path: { template_id: id }, body }));

export function countsOf(t: { questionCount: number; sectionCount: number }): string {
  const q = `${t.questionCount} question${t.questionCount === 1 ? "" : "s"}`;
  const s = `${t.sectionCount} section${t.sectionCount === 1 ? "" : "s"}`;
  return `${q}, ${s}`;
}
