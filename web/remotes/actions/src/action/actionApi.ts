import type { ActionsClient } from "../api/client";
import { unwrap } from "../api/errors";
import {
  abilitiesApiActionsActionsActionIdAbilitiesGet,
  actionActivityApiActionsActionsActionIdActivityGet,
  actionExtensionsApiActionsActionsActionIdExtensionsGet,
  addEvidenceApiActionsActionsActionIdEvidencePost,
  approveApiActionsExtensionsExtensionIdApprovePost,
  archiveApiActionsActionsActionIdArchivePost,
  closeApiActionsActionsActionIdClosePost,
  completeEvidenceApiActionsEvidenceEvidenceIdCompletePost,
  evidenceLinkApiActionsEvidenceEvidenceIdLinkGet,
  getActionApiActionsActionsActionIdGet,
  listEvidenceApiActionsActionsActionIdEvidenceGet,
  rejectApiActionsActionsActionIdRejectPost,
  rejectApiActionsExtensionsExtensionIdRejectPost,
  removeEvidenceApiActionsEvidenceEvidenceIdRemovePost,
  reopenApiActionsActionsActionIdReopenPost,
  requestExtensionApiActionsActionsActionIdExtensionsPost,
  restoreApiActionsActionsActionIdRestorePost,
  saveResolutionApiActionsActionsActionIdResolutionPut,
  startApiActionsActionsActionIdStartPost,
  submitApiActionsActionsActionIdSubmitPost,
} from "../api/generated/actions/sdk.gen";
import type {
  AbilitiesOut,
  ActionOut,
  ActivityOut,
  EvidenceCreated,
  EvidenceOut,
  ExtensionOut,
  PageActivityOut,
  ResolutionIn,
} from "../api/generated/actions/types.gen";

export type { AbilitiesOut, ActionOut, ActivityOut, EvidenceCreated, EvidenceOut, ExtensionOut, ResolutionIn };

export type Resolution = NonNullable<AbilitiesOut["resolutionRequirements"]>[number];
export type EvidenceKind = EvidenceOut["kind"];

/** Resolution fields in the order the page shows them (FR-006-09). */
export const RESOLUTION_FIELDS: { key: Resolution; camel: keyof ResolutionIn; label: string }[] = [
  { key: "root_cause", camel: "rootCause", label: "Root cause" },
  { key: "resolution_summary", camel: "resolutionSummary", label: "Resolution summary" },
  { key: "corrective_action", camel: "correctiveAction", label: "Corrective action" },
  { key: "preventive_action", camel: "preventiveAction", label: "Preventive action" },
  { key: "estimated_cost", camel: "estimatedCost", label: "Estimated cost" },
];

/** How the submit refusal's missing items read (server `missing_items` details). */
export const MISSING_NAMES: Record<string, string> = {
  photo: "a photo",
  file: "a PDF file",
  note: "a note",
  root_cause: "the root cause",
  resolution_summary: "the resolution summary",
  corrective_action: "the corrective action",
  preventive_action: "the preventive action",
  estimated_cost: "the estimated cost",
};

export type Loaded = {
  action: ActionOut;
  abilities: AbilitiesOut;
  evidence: EvidenceOut[];
  extensions: ExtensionOut[];
};

export async function loadAction(client: ActionsClient, id: string, signal?: AbortSignal): Promise<Loaded> {
  const path = { action_id: id };
  const [action, abilities, evidence, extensions] = await Promise.all([
    unwrap(getActionApiActionsActionsActionIdGet({ client, signal, path })),
    unwrap(abilitiesApiActionsActionsActionIdAbilitiesGet({ client, signal, path })),
    unwrap(listEvidenceApiActionsActionsActionIdEvidenceGet({ client, signal, path })),
    unwrap(actionExtensionsApiActionsActionsActionIdExtensionsGet({ client, signal, path })),
  ]);
  return { action, abilities, evidence, extensions };
}

export function loadActivity(client: ActionsClient, id: string, page: number, signal?: AbortSignal): Promise<PageActivityOut> {
  return unwrap(
    actionActivityApiActionsActionsActionIdActivityGet({ client, signal, path: { action_id: id }, query: { page, size: 20 } }),
  );
}

/** Every move on the action; each answers the changed action. */
export function moves(client: ActionsClient, id: string) {
  const path = { action_id: id };
  return {
    start: () => unwrap(startApiActionsActionsActionIdStartPost({ client, path })),
    save: (body: ResolutionIn) => unwrap(saveResolutionApiActionsActionsActionIdResolutionPut({ client, path, body })),
    submit: () => unwrap(submitApiActionsActionsActionIdSubmitPost({ client, path })),
    close: () => unwrap(closeApiActionsActionsActionIdClosePost({ client, path })),
    reject: (reason: string) => unwrap(rejectApiActionsActionsActionIdRejectPost({ client, path, body: { reason } })),
    reopen: (reason: string) => unwrap(reopenApiActionsActionsActionIdReopenPost({ client, path, body: { reason } })),
    archive: (reason: string) =>
      unwrap(archiveApiActionsActionsActionIdArchivePost({ client, path, body: { reason: reason || null } })),
    restore: () => unwrap(restoreApiActionsActionsActionIdRestorePost({ client, path })),
    requestExtension: (requestedDueAt: string, reason: string) =>
      unwrap(requestExtensionApiActionsActionsActionIdExtensionsPost({ client, path, body: { requestedDueAt, reason } })),
  };
}

export function decideExtension(client: ActionsClient, extensionId: string) {
  const path = { extension_id: extensionId };
  return {
    approve: (note: string) =>
      unwrap(approveApiActionsExtensionsExtensionIdApprovePost({ client, path, body: { note: note || null } })),
    reject: (reason: string) => unwrap(rejectApiActionsExtensionsExtensionIdRejectPost({ client, path, body: { reason } })),
  };
}

export function evidenceCalls(client: ActionsClient, actionId: string) {
  return {
    addNote: (note: string) =>
      unwrap(addEvidenceApiActionsActionsActionIdEvidencePost({ client, path: { action_id: actionId }, body: { kind: "note", note } })),
    add: (body: { kind: "photo" | "file"; fileName: string; contentType: string; size: number }) =>
      unwrap(addEvidenceApiActionsActionsActionIdEvidencePost({ client, path: { action_id: actionId }, body })),
    complete: (id: string) => unwrap(completeEvidenceApiActionsEvidenceEvidenceIdCompletePost({ client, path: { evidence_id: id } })),
    remove: (id: string) =>
      unwrap(removeEvidenceApiActionsEvidenceEvidenceIdRemovePost({ client, path: { evidence_id: id } })),
    link: (id: string) => unwrap(evidenceLinkApiActionsEvidenceEvidenceIdLinkGet({ client, path: { evidence_id: id } })),
  };
}

/** The resolution body from the form's text, dropping empty fields (the service drops them too). */
export function resolutionBody(values: Record<string, string>): { body: ResolutionIn; error: string | null } {
  const body: ResolutionIn = {};
  for (const f of RESOLUTION_FIELDS) {
    const text = (values[f.key] ?? "").trim();
    if (!text) continue;
    if (f.key === "estimated_cost") {
      const n = Number(text);
      if (!Number.isFinite(n) || n < 0 || n > 1_000_000_000) {
        return { body, error: "Enter the estimated cost as a number from 0 to 1,000,000,000." };
      }
      body.estimatedCost = n;
    } else {
      (body as Record<string, unknown>)[f.camel] = text;
    }
  }
  return { body, error: null };
}

/** The form's text from the action's stored resolution (snake_case keys, as the service keeps them). */
export function resolutionValues(resolution: Record<string, unknown>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const f of RESOLUTION_FIELDS) {
    const v = resolution[f.key];
    out[f.key] = v === undefined || v === null ? "" : String(v);
  }
  return out;
}
