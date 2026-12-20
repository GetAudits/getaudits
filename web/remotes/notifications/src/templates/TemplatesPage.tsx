import { Button, Dialog, FormErrors, TextArea, TextField, useToast, type Column, type FormError } from "@getaudits/ui-kit";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  archiveTemplateApiNotificationsTemplatesTemplateIdArchivePost,
  createTemplateApiNotificationsTemplatesPost,
  editTemplateApiNotificationsTemplatesTemplateIdPut,
  listTemplatesApiNotificationsTemplatesGet,
  placeholdersApiNotificationsTemplatesPlaceholdersGet,
  previewApiNotificationsTemplatesPreviewPost,
  restoreTemplateApiNotificationsTemplatesTemplateIdRestorePost,
} from "../api/generated/notifications/sdk.gen";
import type { Placeholder, PreviewOut, TemplateOut } from "../api/generated/notifications/types.gen";
import { SETTINGS } from "../features";
import { ArchivableList } from "../shared/ArchivableList";
import { When } from "../shared/When";

type Draft = { name: string; subject: string; body: string };
type Problems = Partial<Record<keyof Draft, string>>;

/** The service's limits (`TemplateIn`), checked before sending. */
export function templateProblems(d: Draft): Problems {
  const out: Problems = {};
  if (!d.name.trim()) out.name = "Enter a name.";
  else if (d.name.trim().length > 120) out.name = "Use at most 120 characters.";
  if (!d.subject.trim()) out.subject = "Enter a subject.";
  else if (d.subject.trim().length > 200) out.subject = "Use at most 200 characters.";
  if (!d.body.trim()) out.body = "Enter the message.";
  else if (d.body.length > 10000) out.body = "Use at most 10,000 characters.";
  return out;
}

function TemplateDialog({ template, onClose, onSaved }: { template: TemplateOut | null; onClose: () => void; onSaved: () => void }) {
  const client = useNotificationsClient();
  const toast = useToast();
  const [d, setD] = useState<Draft>({ name: template?.name ?? "", subject: template?.subject ?? "", body: template?.body ?? "" });
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [placeholders, setPlaceholders] = useState<Placeholder[]>([]);
  const [preview, setPreview] = useState<PreviewOut | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const bodyRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    unwrap(placeholdersApiNotificationsTemplatesPlaceholdersGet({ client, signal: controller.signal })).then(
      (res) => setPlaceholders(res.items),
      (err: unknown) => {
        if (!isAbort(err)) setPlaceholders([]);
      },
    );
    return () => controller.abort();
  }, [client]);

  function insert(key: string) {
    const token = `{{${key}}}`;
    const el = bodyRef.current;
    const at = el ? el.selectionStart : d.body.length;
    const end = el ? el.selectionEnd : d.body.length;
    setD({ ...d, body: `${d.body.slice(0, at)}${token}${d.body.slice(end)}` });
  }

  async function showPreview() {
    const found = templateProblems(d);
    setProblems(found);
    if (found.subject || found.body) return;
    setPreviewing(true);
    try {
      setPreview(await unwrap(previewApiNotificationsTemplatesPreviewPost({ client, body: { subject: d.subject, body: d.body } })));
    } catch (err) {
      setTopError(problemOf(err).message);
    } finally {
      setPreviewing(false);
    }
  }

  async function save() {
    const found = templateProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    const body = { name: d.name.trim(), subject: d.subject.trim(), body: d.body };
    try {
      if (template) await unwrap(editTemplateApiNotificationsTemplatesTemplateIdPut({ client, path: { template_id: template.id }, body: { ...body, version: template.version } }));
      else await unwrap(createTemplateApiNotificationsTemplatesPost({ client, body }));
      toast.show({ tone: "success", message: `${body.name} ${template ? "saved" : "added"}` });
      onSaved();
    } catch (err) {
      const p = problemOf(err);
      setTopError(p.code === "version_conflict" ? "Someone saved this template after you opened it. Close and open it again to see their changes." : p.message);
      setProblems({ name: p.fieldErrors.name, subject: p.fieldErrors.subject, body: p.fieldErrors.body });
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    topError ? { message: topError } : null,
    problems.name ? { message: problems.name, field: "template-name" } : null,
    problems.subject ? { message: problems.subject, field: "template-subject" } : null,
    problems.body ? { message: problems.body, field: "template-body" } : null,
  ].filter((e): e is FormError => e !== null);

  return (
    <Dialog
      open
      size="lg"
      title={template ? `Change ${template.name}` : "Add email template"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="secondary" loading={previewing} onClick={() => void showPreview()}>
            Preview
          </Button>
          <Button loading={saving} onClick={() => void save()}>
            Save
          </Button>
        </>
      }
    >
      <FormErrors errors={errors} />
      <TextField id="template-name" label="Name" required value={d.name} error={problems.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
      <TextField id="template-subject" label="Subject" required value={d.subject} error={problems.subject} onChange={(e) => setD({ ...d, subject: e.target.value })} />
      <TextArea id="template-body" ref={bodyRef} label="Message" required rows={10} value={d.body} error={problems.body} hint="Placeholders such as {{location}} are filled in when the email is sent." onChange={(e) => setD({ ...d, body: e.target.value })} />
      {placeholders.length ? (
        <fieldset className="ga-picklist">
          <legend>Insert a placeholder</legend>
          <div className="ga-toolbar">
            {placeholders.map((p) => (
              <Button key={p.key} size="sm" variant="secondary" aria-label={`Insert ${p.label}`} onClick={() => insert(p.key)}>
                {p.label}
              </Button>
            ))}
          </div>
        </fieldset>
      ) : null}
      {preview ? (
        <section className="ga-preview" aria-label="Preview">
          <h3>Preview with sample values</h3>
          <p>
            <strong>Subject:</strong> {preview.subject}
          </p>
          <iframe className="ga-preview__frame" title="Email preview" sandbox="" srcDoc={preview.html} />
        </section>
      ) : null}
    </Dialog>
  );
}

/** Email templates for distribution rules: Active and Archived, edit and preview (FR-006-32). */
export function TemplatesPage() {
  const client = useNotificationsClient();
  const [editing, setEditing] = useState<{ template: TemplateOut | null } | null>(null);
  const [version, setVersion] = useState(0);
  const load = useCallback(
    (archived: boolean, signal: AbortSignal) => unwrap(listTemplatesApiNotificationsTemplatesGet({ client, signal, query: { archived } })).then((r) => r.items),
    [client],
  );
  const columns: Column<TemplateOut>[] = [
    { key: "name", header: "Name", render: (t) => (t.defaultKey ? `${t.name} (shipped with GetAudits)` : t.name) },
    { key: "subject", header: "Subject", render: (t) => t.subject },
    { key: "updated", header: "Last changed", render: (t) => <When value={t.updatedAt} /> },
  ];
  return (
    <>
      <ArchivableList
        title="Email templates"
        noun="templates"
        addLabel="Add template"
        idPrefix="templates"
        actions={SETTINGS}
        load={load}
        columns={columns}
        archive={(id) => unwrap(archiveTemplateApiNotificationsTemplatesTemplateIdArchivePost({ client, path: { template_id: id } }))}
        restore={(id) => unwrap(restoreTemplateApiNotificationsTemplatesTemplateIdRestorePost({ client, path: { template_id: id } }))}
        onAdd={() => setEditing({ template: null })}
        onEdit={(t) => setEditing({ template: t })}
        version={version}
        archiveMessage="Distribution rules can no longer choose it. A template an active rule uses cannot be archived."
        restoreMessage="Distribution rules can choose it again."
      />
      {editing ? (
        <TemplateDialog
          template={editing.template}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setVersion((n) => n + 1);
          }}
        />
      ) : null}
    </>
  );
}
