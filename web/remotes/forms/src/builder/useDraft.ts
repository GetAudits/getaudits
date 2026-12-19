import { useCallback, useEffect, useRef, useState } from "react";
import type { FormsClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import {
  getDraftApiFormsChecklistsChecklistIdDraftGet,
  saveDraftApiFormsChecklistsChecklistIdDraftPut,
} from "../api/generated/forms/sdk.gen";
import type { Content as ApiContent } from "../api/generated/forms/types.gen";
import type { Content } from "./model";

/** How long after the last change the draft is saved (FR-003-22). */
export const AUTOSAVE_DELAY_MS = 2000;

export type SaveStatus = "saved" | "dirty" | "saving" | "error" | "stale";

export type DraftState =
  | { phase: "loading" }
  | { phase: "failed"; message: string }
  | { phase: "ready"; content: Content; revision: number; hasDraft: boolean };

export type Draft = {
  state: DraftState;
  status: SaveStatus;
  /** Why the last save failed, when status is "error" or "stale". */
  error: string;
  /** Saves that succeeded since the draft was loaded. */
  saved: number;
  /** Apply a change; it is saved about two seconds later. */
  edit: (change: (content: Content) => Content) => void;
  /** Save now if there is anything unsaved. */
  flush: () => void;
  /**
   * Throw away local state and load the draft again (after a stale save, publish or discard).
   * The loaded content stays on screen meanwhile; edits are ignored until the reload is back.
   */
  reload: () => void;
  /** True while a reload is on its way: the content shown is the one from before it. */
  refreshing: boolean;
  /**
   * Save anything unsaved and wait for it. Resolves with the draft's revision once everything is
   * saved, or null if a save failed or was refused (publish uses it, FR-003-30).
   */
  settle: () => Promise<number | null>;
};

/**
 * Loads a checklist's draft and saves changes automatically with a revision check. Only one save
 * runs at a time; changes made during a save are sent right after it. A save refused as out of
 * date stops autosave, so nothing is overwritten, until the user reloads (AC-003-06).
 */
export function useDraft(
  client: FormsClient,
  checklistId: string,
  enabled = true,
  delay = AUTOSAVE_DELAY_MS,
): Draft {
  const [state, setState] = useState<DraftState>({ phase: "loading" });
  const [status, setStatus] = useState<SaveStatus>("saved");
  const [error, setError] = useState("");
  const [loads, setLoads] = useState(0);
  const [saved, setSaved] = useState(0);
  const [refreshing, setRefreshing] = useState(false);

  const content = useRef<Content | null>(null);
  const revision = useRef(0);
  const sentVersion = useRef(0);
  const editVersion = useRef(0);
  const stopped = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mounted = useRef(true);
  const inflight = useRef<Promise<void> | null>(null);
  const failed = useRef(false);
  const loading = useRef(true);

  useEffect(() => {
    const controller = new AbortController();
    loading.current = true;
    // Only the first load shows a spinner; a reload keeps the builder (and its notes, focus and
    // scroll position) on screen until the new draft arrives.
    setState((s) => (s.phase === "ready" ? s : { phase: "loading" }));
    setRefreshing(true);
    unwrap(getDraftApiFormsChecklistsChecklistIdDraftGet({ client, signal: controller.signal, path: { checklist_id: checklistId } }))
      .then((out) => {
        const raw = out.content as Partial<Content>;
        const loaded: Content = { ...raw, scoring: raw.scoring ?? true, pages: raw.pages ?? [] };
        content.current = loaded;
        revision.current = out.revision;
        editVersion.current = 0;
        sentVersion.current = 0;
        stopped.current = false;
        failed.current = false;
        setStatus("saved");
        setError("");
        setSaved(0);
        setState({ phase: "ready", content: loaded, revision: out.revision, hasDraft: out.hasDraft });
        loading.current = false;
        setRefreshing(false);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        loading.current = false;
        setRefreshing(false);
        setState({ phase: "failed", message: problemOf(err).message });
      });
    return () => controller.abort();
  }, [client, checklistId, loads]);

  /** Send unsaved changes, one request at a time, until nothing is left or a save fails. */
  const save = useCallback((): Promise<void> => {
    if (timer.current) {
      clearTimeout(timer.current);
      timer.current = null;
    }
    if (inflight.current) return inflight.current;
    const run = (async () => {
      while (enabled && !stopped.current && content.current && editVersion.current !== sentVersion.current) {
        const version = editVersion.current;
        if (mounted.current) setStatus("saving");
        try {
          const out = await unwrap(
            saveDraftApiFormsChecklistsChecklistIdDraftPut({
              client,
              path: { checklist_id: checklistId },
              body: { revision: revision.current, content: content.current as ApiContent },
            }),
          );
          revision.current = out.revision;
          sentVersion.current = version;
          failed.current = false;
          if (mounted.current) {
            setState((s) => (s.phase === "ready" ? { ...s, revision: out.revision, hasDraft: out.hasDraft } : s));
            setStatus(editVersion.current === version ? "saved" : "dirty");
            setSaved((n) => n + 1);
          }
        } catch (err) {
          const problem = problemOf(err);
          if (problem.code === "stale_draft") stopped.current = true;
          failed.current = true;
          if (mounted.current) {
            setStatus(problem.code === "stale_draft" ? "stale" : "error");
            setError(problem.message);
          }
          return;
        }
      }
    })().finally(() => {
      inflight.current = null;
    });
    inflight.current = run;
    return run;
  }, [client, checklistId, enabled]);

  const edit = useCallback(
    (change: (c: Content) => Content) => {
      if (!enabled || stopped.current || loading.current || !content.current) return;
      const next = change(content.current);
      if (next === content.current) return;
      content.current = next;
      editVersion.current += 1;
      setState((s) => (s.phase === "ready" ? { ...s, content: next } : s));
      setStatus((s) => (s === "saving" ? s : "dirty"));
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => void save(), delay);
    },
    [enabled, save, delay],
  );

  const flush = useCallback(() => void save(), [save]);

  // Save on leaving: a route change unmounts the builder, a tab close fires pagehide.
  useEffect(() => {
    const onHide = () => void save();
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (editVersion.current !== sentVersion.current && !stopped.current) event.preventDefault();
    };
    window.addEventListener("pagehide", onHide);
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => {
      window.removeEventListener("pagehide", onHide);
      window.removeEventListener("beforeunload", onBeforeUnload);
    };
  }, [save]);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      void save();
    };
  }, [save]);

  const reload = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    setLoads((n) => n + 1);
  }, []);

  const settle = useCallback(async (): Promise<number | null> => {
    await save();
    if (stopped.current || failed.current || editVersion.current !== sentVersion.current) return null;
    return revision.current;
  }, [save]);

  return { state, status, error, saved, edit, flush, reload, settle, refreshing };
}
