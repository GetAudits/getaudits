import { Button, FormErrors, SelectField, TextArea, TextField } from "@getaudits/ui-kit";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { useFormsClient, usePlatformClient } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { IndustryOut } from "../library/templatesApi";
import { ACCEPT, fileProblem, myEmail, NOTES_MAX, sendRequest, type RequestOut, type SendDeps } from "./getStartedApi";

type Common = {
  requestsPath: string;
  /** For tests: how the file is posted to the store. */
  deps?: SendDeps;
};

/** After a request is saved: its reference and where to follow it (FR-008-06). */
function Sent({ made, requestsPath, onAnother }: { made: RequestOut; requestsPath: string; onAnother: () => void }) {
  return (
    <section aria-label="Request sent">
      <h2>Request sent</h2>
      <p role="status">
        {`Your reference is ${made.reference}. GetAudits support has been told and will reply by email. `}
        You can follow it on <Link to={requestsPath}>My requests</Link>.
      </p>
      <Button onClick={onAnother}>Send another request</Button>
    </section>
  );
}

/** Shared submit flow: client checks, then upload and save, then the confirmation. */
function useRequestForm() {
  const client = useFormsClient();
  const platform = usePlatformClient();
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<RequestOut | null>(null);
  async function send(body: Parameters<typeof sendRequest>[1], file: File | null, deps?: SendDeps) {
    setErrors([]);
    setBusy(true);
    try {
      const contactEmail = await myEmail(platform);
      setMade(await sendRequest(client, { ...body, contactEmail }, file, deps));
    } catch (err) {
      // A store failure is a plain Error with a message written for people.
      setErrors([{ message: err instanceof ApiFailure ? err.problem.message : err instanceof Error ? err.message : "Something went wrong." }]);
    } finally {
      setBusy(false);
    }
  }
  return { errors, busy, made, send, reset: () => setMade(null) };
}

function NotesField({ value, error, onChange, hint }: { value: string; error?: string; onChange: (v: string) => void; hint: ReactNode }) {
  return (
    <TextArea
      label="Notes"
      required
      maxLength={NOTES_MAX}
      hint={hint}
      value={value}
      error={error}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

/** Build it for me: one file and notes; support builds the checklist (FR-008-06, AC-008-05). */
export function BuildForm({ requestsPath, deps }: Common) {
  const form = useRequestForm();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | undefined>();
  const [notes, setNotes] = useState("");
  const [notesError, setNotesError] = useState<string | undefined>();
  const [formKey, setFormKey] = useState(0);

  if (form.made) {
    return (
      <Sent
        made={form.made}
        requestsPath={requestsPath}
        onAnother={() => {
          form.reset();
          setFile(null);
          setNotes("");
          setFormKey((k) => k + 1);
        }}
      />
    );
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const fe = file ? fileProblem(file) : "Choose a file to send.";
    const ne = notes.trim() ? undefined : "Enter notes so support knows what to build.";
    setFileError(fe ?? undefined);
    setNotesError(ne);
    if (fe || ne) return;
    await form.send({ kind: "build", notes: notes.trim() }, file, deps);
  }

  return (
    <form key={formKey} onSubmit={submit} noValidate aria-label="Build it for me">
      <p>Send us the checklist you use today, on paper or in a file, and GetAudits support will build it for you.</p>
      <FormErrors errors={form.errors} />
      <TextField
        type="file"
        label="Your checklist file"
        required
        accept={ACCEPT}
        hint="PDF, Word, Excel, CSV, JPEG or PNG, up to 10 MB."
        error={fileError}
        onChange={(e) => {
          const chosen = e.target.files?.[0] ?? null;
          setFile(chosen);
          setFileError(chosen ? (fileProblem(chosen) ?? undefined) : undefined);
        }}
      />
      <NotesField
        value={notes}
        error={notesError}
        onChange={setNotes}
        hint="What should the checklist cover? Scoring, sections, who uses it."
      />
      <Button variant="primary" type="submit" disabled={form.busy}>
        {form.busy ? "Sending" : "Submit now"}
      </Button>
    </form>
  );
}

/** Request a template: industry, name and what it must check (FR-008-07). */
export function TemplateRequestForm({ requestsPath, deps, industries, industry }: Common & { industries: IndustryOut[]; industry: string }) {
  const form = useRequestForm();
  const [chosen, setChosen] = useState(industry);
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [nameError, setNameError] = useState<string | undefined>();
  const [notesError, setNotesError] = useState<string | undefined>();

  if (form.made) {
    return (
      <Sent
        made={form.made}
        requestsPath={requestsPath}
        onAnother={() => {
          form.reset();
          setName("");
          setNotes("");
        }}
      />
    );
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const ne = name.trim() ? undefined : "Enter a name for the template.";
    const te = notes.trim() ? undefined : "Enter what the template must check.";
    setNameError(ne);
    setNotesError(te);
    if (ne || te) return;
    await form.send({ kind: "template", industry: chosen || null, name: name.trim(), notes: notes.trim() }, null, deps);
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Request a template">
      <p>Tell us which template you are missing and we will consider adding it to the library.</p>
      <FormErrors errors={form.errors} />
      <SelectField
        label="Industry"
        value={chosen}
        placeholder="Choose an industry"
        options={industries.map((i) => ({ value: i.id, label: i.label }))}
        onChange={(e) => setChosen(e.target.value)}
      />
      <TextField label="Template name" required maxLength={200} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
      <NotesField value={notes} error={notesError} onChange={setNotes} hint="What must it check?" />
      <Button variant="primary" type="submit" disabled={form.busy}>
        {form.busy ? "Sending" : "Submit now"}
      </Button>
    </form>
  );
}
