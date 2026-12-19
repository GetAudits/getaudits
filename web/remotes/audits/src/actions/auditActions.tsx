import { useCan, useHost } from "@getaudits/host-contract";
import { Button, useToast } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState, type ComponentType, type ReactNode } from "react";
import { Link } from "react-router";
import { useActionsClient } from "../api/client";
import { isAbort, unwrap } from "../api/errors";
import { auditActionsApiActionsAuditsAuditIdActionsGet } from "../api/generated/actions/sdk.gen";
import type { ActionOut } from "../api/generated/actions/types.gen";
import type { AuditOut } from "../api/generated/audits/types.gen";

/** The actions module's rights this module checks (006 plan A5); the actions service checks again. */
export const ACTION_RIGHTS = { view: "action:portal:view", create: "action:portal:create" } as const;

const STATUS_LABEL: Record<ActionOut["status"], string> = {
  open: "Open",
  in_progress: "In progress",
  submitted: "Submitted",
  rejected: "Rejected",
  closed: "Closed",
};

/**
 * The audit question an action is raised from, as the actions module's exposed `./RaiseAction`
 * takes it (`AuditSource` in web/remotes/actions/src/raise/raiseModel.ts). Remotes never import
 * each other, so the shape is repeated here; the actions service checks every field again.
 */
export type AuditSource = {
  auditId: string;
  questionId: string;
  questionText: string;
  locationId: string;
  locationName: string;
  timeZone: string;
  checklistId: string;
  checklistName: string;
  versionId: string;
  departmentIds: string[];
  reportNo: string;
  auditDate: string;
};

/** The props of the actions module's `./RaiseAction` (its `RaiseDialogProps`). */
export type RaiseActionProps = {
  open: boolean;
  onClose: () => void;
  onRaised: (action: ActionOut) => void;
  source?: AuditSource | null;
};

export type QuestionRef = { id: string; text: string };

export function sourceOf(audit: AuditOut, question: QuestionRef): AuditSource {
  return {
    auditId: audit.id,
    questionId: question.id,
    questionText: question.text,
    locationId: audit.location.id,
    locationName: audit.location.name,
    timeZone: audit.location.timeZone,
    checklistId: audit.checklistId,
    checklistName: audit.checklistName,
    versionId: audit.versionId,
    departmentIds: audit.departmentIds,
    reportNo: audit.reportNo,
    auditDate: audit.auditDate,
  };
}

export type AuditActions = {
  forQuestion: (questionId: string) => ActionOut[];
  canRaise: boolean;
  raise: (question: QuestionRef) => void;
  /** Load and raise problems, for the top of the page. */
  notice: ReactNode;
  /** The Create action dialog, once loaded; render it once per page. */
  dialog: ReactNode;
};

/**
 * The actions raised on an audit's questions and Raise action (FR-006-19). The list comes from
 * the actions service; the Create action dialog is the actions module's `./RaiseAction`, loaded
 * through the host only when first needed. Pass null while no audit is shown.
 */
export function useAuditActions(audit: AuditOut | null): AuditActions {
  const host = useHost();
  const client = useActionsClient();
  const toast = useToast();
  const canView = useCan(ACTION_RIGHTS.view);
  const canCreate = useCan(ACTION_RIGHTS.create);
  const [items, setItems] = useState<ActionOut[]>([]);
  const [loadFailed, setLoadFailed] = useState(false);
  const [source, setSource] = useState<AuditSource | null>(null);
  const [Raise, setRaise] = useState<ComponentType<RaiseActionProps> | null>(null);
  const [raiseFailed, setRaiseFailed] = useState(false);
  const auditId = audit?.id ?? null;

  useEffect(() => {
    setItems([]);
    setLoadFailed(false);
    if (!auditId || !canView) return;
    const ctrl = new AbortController();
    unwrap(auditActionsApiActionsAuditsAuditIdActionsGet({ client, path: { audit_id: auditId }, signal: ctrl.signal })).then(
      setItems,
      (err) => {
        if (!isAbort(err)) setLoadFailed(true);
      },
    );
    return () => ctrl.abort();
  }, [client, auditId, canView]);

  const raise = useCallback(
    (question: QuestionRef) => {
      if (!audit) return;
      setRaiseFailed(false);
      setSource(sourceOf(audit, question));
      if (Raise) return;
      host
        .loadModule("actions", "RaiseAction")
        .then((mod) => {
          if (typeof mod.default !== "function") throw new Error("RaiseAction is not a component");
          const component = mod.default as ComponentType<RaiseActionProps>;
          setRaise(() => component);
        })
        .catch(() => {
          setSource(null);
          setRaiseFailed(true);
        });
    },
    [audit, host, Raise],
  );

  const forQuestion = useCallback((questionId: string) => items.filter((a) => a.questionId === questionId), [items]);

  const notice =
    loadFailed || raiseFailed ? (
      <div className="ga-audits-actions__notice" role="alert">
        {loadFailed ? <p>Actions on this audit could not be loaded. Reload the page to try again.</p> : null}
        {raiseFailed ? <p>Create action could not be loaded. Check your connection and try again.</p> : null}
      </div>
    ) : null;

  const dialog = Raise ? (
    <Raise
      open={source !== null}
      source={source}
      onClose={() => setSource(null)}
      onRaised={(created) => {
        setItems((list) => [...list.filter((a) => a.id !== created.id), created]);
        setSource(null);
        toast.show({ message: `Action ${created.number} raised`, tone: "success" });
      }}
    />
  ) : null;

  return {
    forQuestion,
    canRaise: canCreate && !!audit && !audit.archived,
    raise,
    notice,
    dialog,
  };
}

/**
 * A question's actions, linking to each, and Raise action where the person may raise one. Inside
 * the question's own group (the run screen) pass `nested`, so the group is just "Actions" and
 * the question's name is not repeated.
 */
export function QuestionActions({ ctl, question, nested = false }: { ctl: AuditActions; question: QuestionRef; nested?: boolean }) {
  const items = ctl.forQuestion(question.id);
  if (items.length === 0 && !ctl.canRaise) return null;
  return (
    <div className="ga-audits-actions" role="group" aria-label={nested ? "Actions" : `Actions for ${question.text}`}>
      {items.length ? (
        <ul className="ga-audits-actions__list">
          {items.map((a) => (
            <li key={a.id}>
              <Link to={`/actions/${a.id}`}>{a.number}</Link> <span>{a.title}</span>{" "}
              <span className="ga-audits-actions__status">{`(${STATUS_LABEL[a.status]})`}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {ctl.canRaise ? (
        <Button variant="secondary" aria-label={`Raise action for ${question.text}`} onClick={() => ctl.raise(question)}>
          Raise action
        </Button>
      ) : null}
    </div>
  );
}
