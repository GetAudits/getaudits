import { useHost } from "@getaudits/host-contract";
import { useCallback, useState, type ComponentType, type ReactNode } from "react";

/** A checklist draft as the forms remote's `UseAiDraft` takes it (FR-010-06, 09, 13). */
export type OpenableDraft = {
  name: string;
  description: string;
  content: unknown;
  questionCount: number;
  sectionCount: number;
  label: string;
  unreadable?: { page: number | null; text: string }[];
};

type UseAiDraftProps = { draft: OpenableDraft; onClose: () => void; onRetry?: () => void };

/**
 * Opens a draft in the forms remote's `UseAiDraft` (preview, Use this draft, Checklist details,
 * the builder), so Copilot and the checklists page share one flow and forms owns the checklist.
 * The module loads the first time a draft is opened.
 */
export function useDraftOpener(): { open: (draft: OpenableDraft) => void; element: ReactNode; failed: boolean } {
  const host = useHost();
  const [Module, setModule] = useState<ComponentType<UseAiDraftProps> | null>(null);
  const [draft, setDraft] = useState<OpenableDraft | null>(null);
  const [failed, setFailed] = useState(false);

  const open = useCallback(
    (next: OpenableDraft) => {
      setFailed(false);
      setDraft(next);
      if (Module) return;
      host
        .loadModule("forms", "UseAiDraft")
        .then((mod) => {
          if (typeof mod.default !== "function") throw new Error("UseAiDraft is not a component");
          const component = mod.default as ComponentType<UseAiDraftProps>;
          setModule(() => component);
        })
        .catch(() => {
          setDraft(null);
          setFailed(true);
        });
    },
    [host, Module],
  );

  const element = Module && draft ? <Module draft={draft} onClose={() => setDraft(null)} /> : null;
  return { open, element, failed };
}
