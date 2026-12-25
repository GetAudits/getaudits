import { Button, ConfirmDialog, Dialog } from "@getaudits/ui-kit";
import { useState } from "react";
import { useNavigate } from "react-router";
import type { FormsClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import {
  discardDraftApiFormsChecklistsChecklistIdDiscardDraftPost,
  publishApiFormsChecklistsChecklistIdPublishPost,
  unpublishApiFormsChecklistsChecklistIdUnpublishPost,
  versionToDraftApiFormsChecklistsChecklistIdVersionsNumberToDraftPost,
} from "../api/generated/forms/sdk.gen";
import type { ProblemOut } from "../api/generated/forms/types.gen";
import type { ChecklistOut } from "../library/checklistsApi";
import { containerOf, findQuestion, questionLabel, type Content } from "./model";
import { RowMenu } from "../shared/RowMenu";
import { UsedBy } from "../uses/UsedBy";
import { Preview } from "./Preview";
import type { Draft } from "./useDraft";
import { VersionHistory } from "./VersionHistory";

type Props = {
  client: FormsClient;
  checklist: ChecklistOut;
  onChecklist: (next: ChecklistOut) => void;
  draft: Draft;
  content: Content;
  /** Edit access and not archived: publish, discard and start a draft from a version. */
  editable: boolean;
  /** Full access: unpublish (003 plan A9). */
  canArchive: boolean;
  onShowProblem: (problem: ProblemOut) => void;
  onNotice: (message: string) => void;
  /** Shows "Rename checklist" in the More menu (018 T7). */
  onRename?: () => void;
  /** The page that shows where this checklist is used (028). */
  usesPath: string;
};

/** Where a publish problem is, in words: page, section and question. */
export function problemPlace(content: Content, p: ProblemOut): string {
  const parts: string[] = [];
  const page = content.pages.find((x) => x.id === p.pageId);
  if (page) parts.push(page.title?.trim() || "Untitled page");
  const box = p.sectionId ? containerOf(content, p.sectionId)?.container : undefined;
  if (box) parts.push(box.title?.trim() || "Untitled section");
  const q = p.questionId ? findQuestion(content, p.questionId)?.question : undefined;
  if (q) parts.push(`"${questionLabel(q)}"`);
  return parts.join(", ");
}

/**
 * Publish, discard, unpublish, version history and preview (FR-003-21, 30 to 34). Publish first
 * saves anything unsaved and sends the saved revision, so what is published is what was checked.
 */
export function Lifecycle({ client, checklist, onChecklist, draft, content, editable, canArchive, onShowProblem, onNotice, onRename, usesPath }: Props) {
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<ProblemOut[] | null>(null);
  const [confirm, setConfirm] = useState<"discard" | "unpublish" | null>(null);
  const [history, setHistory] = useState(false);
  const [preview, setPreview] = useState(false);
  const [note, setNote] = useState("");
  const navigate = useNavigate();
  const path = { checklist_id: checklist.id };
  const hasDraft = draft.state.phase === "ready" && (draft.state.hasDraft || draft.saved > 0);
  const published = checklist.publishedVersion !== null && checklist.publishedVersion !== undefined;
  const canPublish = editable && (hasDraft || (published && !checklist.inUse));

  const publish = async () => {
    setBusy(true);
    setNote("");
    try {
      const revision = await draft.settle();
      if (revision === null) {
        onNotice("The draft could not be saved, so it was not published.");
        return;
      }
      const before = checklist.publishedVersion;
      const out = await unwrap(
        publishApiFormsChecklistsChecklistIdPublishPost({ client, path, body: revision > 0 ? { revision } : {} }),
      );
      onChecklist(out);
      setNote(out.publishedVersion !== before ? `Version ${out.publishedVersion} published.` : "Back in use for new audits.");
      draft.reload();
    } catch (err) {
      const problem = problemOf(err);
      const listed = (problem.details as { problems?: ProblemOut[] } | undefined)?.problems;
      if (problem.code === "invalid_content" && listed?.length) setProblems(listed);
      else onNotice(problem.message);
    } finally {
      setBusy(false);
    }
  };

  const run = async (action: "discard" | "unpublish") => {
    setBusy(true);
    try {
      const call =
        action === "discard"
          ? discardDraftApiFormsChecklistsChecklistIdDiscardDraftPost({ client, path })
          : unpublishApiFormsChecklistsChecklistIdUnpublishPost({ client, path });
      onChecklist(await unwrap(call));
      setNote(action === "discard" ? "Draft discarded." : "");
      if (action === "discard") draft.reload();
    } catch (err) {
      onNotice(problemOf(err).message);
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  };

  const startDraft = async (number: number) => {
    const revision = await draft.settle();
    if (revision === null) {
      onNotice("The draft could not be saved, so it was not replaced.");
      return;
    }
    try {
      await unwrap(versionToDraftApiFormsChecklistsChecklistIdVersionsNumberToDraftPost({ client, path: { ...path, number }, body: { revision } }));
      onChecklist({ ...checklist, status: "changes" });
      setNote(`Draft started from version ${number}.`);
      draft.reload();
    } catch (err) {
      onNotice(problemOf(err).message);
    }
  };

  return (
    <>
      <div className="ga-actions" role="group" aria-label="Checklist actions">
        <Button size="sm" onClick={() => setPreview(true)}>
          Preview
        </Button>
        {canPublish && (
          <Button size="sm" variant="primary" loading={busy} onClick={() => void publish()}>
            Publish
          </Button>
        )}
        {/* Less used actions sit in one menu, so the bar keeps one row (018 T7). */}
        <RowMenu
          label="More checklist actions"
          items={[
            ...(onRename ? [{ label: "Rename checklist", onSelect: onRename }] : []),
            { label: "Where it is used", onSelect: () => navigate(usesPath) },
            ...(published ? [{ label: "Version history", onSelect: () => setHistory(true) }] : []),
            ...(editable && published && hasDraft ? [{ label: "Discard draft", onSelect: () => setConfirm("discard") }] : []),
            ...(canArchive && !checklist.archived && checklist.inUse
              ? [{ label: "Unpublish", onSelect: () => setConfirm("unpublish"), tone: "danger" as const }]
              : []),
          ]}
        />
      </div>
      {/* Before a new version goes out, who it reaches (FR-028-06). */}
      {published && hasDraft ? <UsedBy checklistId={checklist.id} usesPath={usesPath} /> : null}
      {published && !checklist.inUse && <p className="ga-builder__readonly">Not in use for new audits.</p>}
      {note && <p className="ga-builder__readonly">{note}</p>}

      <ConfirmDialog
        open={confirm !== null}
        title={confirm === "discard" ? "Discard draft?" : "Unpublish checklist?"}
        message={
          confirm === "discard"
            ? `Your changes since version ${checklist.publishedVersion ?? ""} will be lost. The published version stays as it is.`
            : "New audits can no longer use this checklist. Audits already started keep their version. Publish it again to bring it back."
        }
        tone="danger"
        confirmLabel={confirm === "discard" ? "Discard" : "Unpublish"}
        busy={busy}
        onCancel={() => setConfirm(null)}
        onConfirm={() => confirm && void run(confirm)}
      />

      <Dialog
        open={problems !== null}
        title="Fix these before publishing"
        description="Nothing was published."
        onClose={() => setProblems(null)}
        footer={<Button onClick={() => setProblems(null)}>Close</Button>}
      >
        <ul className="ga-builder__problems">
          {(problems ?? []).map((p, i) => {
            const q = p.questionId ? findQuestion(content, p.questionId)?.question : undefined;
            const place = problemPlace(content, p);
            return (
              <li key={`${p.code}-${i}`}>
                <span>{place ? `${place}: ${p.message}` : p.message}</span>{" "}
                {(q || p.pageId) && (
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={q ? `Show ${questionLabel(q)}` : `Show ${place || "page"}`}
                    onClick={() => {
                      setProblems(null);
                      onShowProblem(p);
                    }}
                  >
                    Show
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      </Dialog>

      {history && (
        <VersionHistory client={client} checklistId={checklist.id} editable={editable} onClose={() => setHistory(false)} onStartDraft={startDraft} />
      )}

      {preview && (
        <Dialog
          open
          size="lg"
          title={`Preview: ${checklist.name}`}
          onClose={() => setPreview(false)}
          footer={<Button onClick={() => setPreview(false)}>Close preview</Button>}
        >
          <Preview content={content} />
        </Dialog>
      )}
    </>
  );
}
