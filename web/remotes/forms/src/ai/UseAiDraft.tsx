import { Button, Dialog, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { useNavigate } from "react-router";
import { useFormsClient } from "../api/client";
import { createChecklistApiFormsChecklistsPost } from "../api/generated/forms/sdk.gen";
import type { ChecklistCreateIn, ChecklistOut } from "../api/generated/forms/types.gen";
import { unwrap } from "../api/errors";
import { ChecklistDetailsDialog } from "../library/ChecklistDetailsDialog";
import { ChecklistContent, type Content } from "../shared/ChecklistContent";
import { useLookups } from "../shared/useLookups";

/** A checklist draft from Copilot: Create with AI, Convert document or a chat draft card. */
export type AiDraft = {
  name: string;
  description: string;
  content: unknown;
  questionCount: number;
  sectionCount: number;
  /** "AI draft. Check it before you rely on it." (FR-010-16). */
  label: string;
  /** Convert document: questions the model could not read, with their page (FR-010-09). */
  unreadable?: { page: number | null; text: string }[];
};

export type UseAiDraftProps = {
  draft: AiDraft;
  onClose: () => void;
  /** Try again asks for a new draft; left out where there is nothing to ask again. */
  onRetry?: () => void;
  /** Where the builder is; the forms remote's own path when it is loaded elsewhere. */
  builderPath?: (id: string) => string;
};

function plural(n: number, one: string): string {
  return `${n} ${one}${n === 1 ? "" : "s"}`;
}

/**
 * The draft's preview with Use this draft and Try again (FR-010-06), then the Checklist details
 * dialog with the name filled in. Saving creates a draft checklist labelled AI draft (FR-010-07)
 * and opens it in the builder. Exposed as `forms/UseAiDraft` for the copilot remote's draft cards
 * (FR-010-13), so both modules use the one flow.
 */
export default function UseAiDraft({ draft, onClose, onRetry, builderPath }: UseAiDraftProps) {
  const client = useFormsClient();
  const lookups = useLookups();
  const navigate = useNavigate();
  const toast = useToast();
  const [step, setStep] = useState<"preview" | "details">("preview");
  const builder = builderPath ?? ((id: string) => `/forms/builder/${id}`);

  if (step === "details") {
    return (
      <ChecklistDetailsDialog
        lookups={lookups}
        title="Use this draft"
        submitLabel="Create and open"
        initialName={draft.name}
        onClose={onClose}
        onSave={async (body) => {
          const created: ChecklistOut = await unwrap(
            createChecklistApiFormsChecklistsPost({
              client,
              body: { ...body, origin: "ai", content: draft.content as ChecklistCreateIn["content"] },
            }),
          );
          toast.show({ message: `${created.name} created as an AI draft`, tone: "success" });
          onClose();
          navigate(builder(created.id));
        }}
      />
    );
  }

  const unreadable = draft.unreadable ?? [];
  return (
    <Dialog
      open
      title={`Preview: ${draft.name}`}
      description={`${plural(draft.questionCount, "question")} in ${plural(draft.sectionCount, "section")}.`}
      onClose={onClose}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
          {onRetry ? (
            <Button variant="secondary" onClick={onRetry}>
              Try again
            </Button>
          ) : null}
          <Button variant="primary" onClick={() => setStep("details")}>
            Use this draft
          </Button>
        </>
      }
    >
      <p className="ga-forms-ai-label">
        <strong>AI draft.</strong> {draft.label.replace(/^AI draft\.\s*/, "")}
      </p>
      {draft.description ? <p>{draft.description}</p> : null}
      {unreadable.length > 0 ? (
        <section aria-labelledby="ga-forms-unreadable">
          <h3 id="ga-forms-unreadable">Could not read</h3>
          <p>Add these by hand if you need them.</p>
          <ul>
            {unreadable.map((u, i) => (
              <li key={i}>
                {u.page ? `Page ${u.page}: ` : ""}
                {u.text}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      <ChecklistContent content={draft.content as Content} />
    </Dialog>
  );
}
