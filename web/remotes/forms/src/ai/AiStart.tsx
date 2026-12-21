import { Button, Dialog, SelectField, Spinner, TextArea, TextField } from "@getaudits/ui-kit";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { useFormsClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { listIndustries, type IndustryOut } from "../library/templatesApi";
import {
  ACCEPT,
  convertFiles,
  createDraft,
  filesProblem,
  FILES_RULE,
  LABEL,
  SCORING_OPTIONS,
  useCopilotClient,
  type Industry,
  type Scoring,
} from "./copilotApi";
import UseAiDraft, { type AiDraft } from "./UseAiDraft";

export type AiStartMode = "create" | "convert";

type Props = {
  mode: AiStartMode;
  onClose: () => void;
  builderPath: (id: string) => string;
};

const MIN_TEXT = 10;
const MAX_TEXT = 2000;
const MIN_QUESTIONS = 10;
const MAX_QUESTIONS = 60;

/**
 * Create with AI (FR-010-05) and Convert document (FR-010-08): the request dialog, its progress
 * with Cancel, then the draft's preview, Use this draft and the builder (UseAiDraft). Try again
 * asks once more with the same request. Loaded only when one is opened, so the library page
 * does not carry it.
 */
export default function AiStart({ mode, onClose, builderPath }: Props) {
  const forms = useFormsClient();
  const copilot = useCopilotClient();
  const [industries, setIndustries] = useState<IndustryOut[]>([]);
  const [description, setDescription] = useState("");
  const [industry, setIndustry] = useState("");
  const [scoring, setScoring] = useState<Scoring>("pass_fail");
  const [questions, setQuestions] = useState("20");
  const [files, setFiles] = useState<File[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [step, setStep] = useState<string | null>(null);
  const [draft, setDraft] = useState<AiDraft | null>(null);
  const running = useRef<AbortController | null>(null);
  const fileId = useId();

  useEffect(() => {
    const abort = new AbortController();
    listIndustries(forms, abort.signal).then(setIndustries, () => undefined);
    return () => abort.abort();
  }, [forms]);

  useEffect(() => () => running.current?.abort(), []);

  const count = Number(questions);
  const descriptionError =
    description.trim().length > 0 && description.trim().length < MIN_TEXT ? `Describe the checklist in at least ${MIN_TEXT} characters.` : undefined;
  const questionsError =
    !Number.isInteger(count) || count < MIN_QUESTIONS || count > MAX_QUESTIONS
      ? `Enter a whole number from ${MIN_QUESTIONS} to ${MAX_QUESTIONS}.`
      : undefined;
  const ready =
    mode === "create" ? description.trim().length >= MIN_TEXT && !questionsError : files.length > 0 && !filesProblem(files);

  async function generate() {
    if (!ready || step) return;
    setProblem(null);
    setDraft(null);
    const ctrl = new AbortController();
    running.current = ctrl;
    const options = { scoring, industry: (industry || null) as Industry | null };
    try {
      if (mode === "create") {
        setStep("Generating the draft. This can take a minute.");
        const out = await createDraft(copilot, { description: description.trim(), questions: count, ...options }, ctrl.signal);
        setDraft({ ...out, label: out.label ?? LABEL });
      } else {
        const out = await convertFiles(copilot, files, options, setStep, ctrl.signal);
        setDraft({ ...out, label: out.label ?? LABEL });
      }
    } catch (err) {
      if (isAbort(err) || ctrl.signal.aborted) return;
      setProblem(err instanceof Error && !("problem" in err) ? err.message : problemOf(err).message);
    } finally {
      if (running.current === ctrl) running.current = null;
      setStep(null);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void generate();
  }

  function cancel() {
    running.current?.abort();
    running.current = null;
    setStep(null);
  }

  if (draft) {
    return <UseAiDraft draft={draft} onClose={onClose} onRetry={() => void generate()} builderPath={builderPath} />;
  }

  const title = mode === "create" ? "Create with AI" : "Convert document";
  const formId = `${fileId}-form`;
  return (
    <Dialog
      open
      title={title}
      description={
        mode === "create"
          ? "Describe the checklist and Copilot drafts it. You check and edit the draft before anyone uses it."
          : "Copilot turns a paper or digital checklist into a draft. The files are deleted within a day and never attached to the checklist."
      }
      onClose={step ? cancel : onClose}
      size="md"
      footer={
        step ? (
          <Button variant="secondary" onClick={cancel}>
            Cancel
          </Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Close
            </Button>
            <Button type="submit" form={formId} variant="primary" disabled={!ready}>
              {mode === "create" ? "Generate" : "Convert"}
            </Button>
          </>
        )
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <fieldset disabled={step !== null} className="ga-forms-ai-fields">
          {mode === "create" ? (
            <TextArea
              label="Describe the checklist"
              required
              rows={4}
              maxLength={MAX_TEXT}
              value={description}
              hint={`${MIN_TEXT} to ${MAX_TEXT} characters, for example: a monthly fire safety walk round for a small office.`}
              error={descriptionError}
              onChange={(e) => setDescription(e.target.value)}
            />
          ) : (
            <div className="ga-forms-ai-files">
              <label htmlFor={fileId}>Files</label>
              <p className="ga-forms-ai-hint" id={`${fileId}-hint`}>
                {FILES_RULE}
              </p>
              <input
                id={fileId}
                type="file"
                accept={ACCEPT}
                multiple
                aria-describedby={`${fileId}-hint`}
                onChange={(e) => {
                  const picked = Array.from(e.target.files ?? []);
                  setFiles(picked);
                  setProblem(picked.length ? filesProblem(picked) : null);
                }}
              />
            </div>
          )}
          <SelectField
            label="Industry"
            value={industry}
            placeholder="Any industry"
            options={industries.map((i) => ({ value: i.id, label: i.label }))}
            onChange={(e) => setIndustry(e.target.value)}
          />
          <SelectField
            label="Scoring"
            value={scoring}
            options={SCORING_OPTIONS}
            onChange={(e) => setScoring(e.target.value as Scoring)}
          />
          {mode === "create" ? (
            <TextField
              label="Approximate number of questions"
              type="number"
              inputMode="numeric"
              min={MIN_QUESTIONS}
              max={MAX_QUESTIONS}
              value={questions}
              error={questionsError}
              onChange={(e) => setQuestions(e.target.value)}
            />
          ) : null}
        </fieldset>
      </form>
      <div role="status" className="ga-forms-ai-step">
        {step ? <Spinner label={step} /> : null}
      </div>
      {problem ? (
        <p role="alert" className="ga-forms-ai-problem">
          {problem}
        </p>
      ) : null}
      <p className="ga-forms-ai-hint">{LABEL}</p>
    </Dialog>
  );
}
