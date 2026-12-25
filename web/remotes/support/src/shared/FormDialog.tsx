import { Button, Dialog, FormErrors } from "@getaudits/ui-kit";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { problemOf, type ApiProblem } from "../api/errors";

export type FormDialogProps = {
  title: string;
  save: string;
  /** Checks and sends the form. Return false when a field needs attention; throw what the server refused. */
  onSave: () => Promise<boolean | void>;
  onClose: () => void;
  /** The fields; given the message the server or `onSave` left for one of them. */
  children: (errorOf: (field: string) => string | undefined) => ReactNode;
};

/** A short form over the page. A refusal shows beside its field when it names one, else on top. */
export function FormDialog({ title, save, onSave, onClose, children }: FormDialogProps) {
  const id = useId();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const field = (problem?.details as { field?: string } | null | undefined)?.field;
  const errorOf = (name: string) => problem?.fieldErrors[name] ?? (field === name ? problem?.message : undefined);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      if ((await onSave()) !== false) return onClose();
    } catch (err) {
      setProblem(problemOf(err));
    }
    setBusy(false);
  }
  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={id} disabled={busy}>
            {save}
          </Button>
        </>
      }
    >
      <form id={id} onSubmit={submit} noValidate>
        <FormErrors errors={problem && !field && !Object.keys(problem.fieldErrors).length ? [{ message: problem.message }] : []} />
        {children(errorOf)}
      </form>
    </Dialog>
  );
}
