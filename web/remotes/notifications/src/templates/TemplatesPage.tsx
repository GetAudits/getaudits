import { useCan } from "@getaudits/host-contract";
import { ArchiveSwitch, Button, ConfirmDialog, EmptyState, ErrorPanel, FormErrors, PageHeader, Spinner, TextArea, TextField, useToast, type FormError } from "@getaudits/ui-kit";
import { useEffect, useRef, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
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

const EMPTY: Draft = { name: "", subject: "", body: "" };
const draftOf = (t: TemplateOut | null): Draft => (t ? { name: t.name, subject: t.subject, body: t.body } : EMPTY);

/** The email with sample values, asked of the service a moment after the last change. */
function LivePreview({ subject, body }: { subject: string; body: string }) {
  const client = useNotificationsClient();
  const [preview, setPreview] = useState<PreviewOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!subject.trim() || !body.trim()) {
      setPreview(null);
      setError(null);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      unwrap(previewApiNotificationsTemplatesPreviewPost({ client, signal: controller.signal, body: { subject, body } })).then(
        (out) => {
          setPreview(out);
          setError(null);
        },
        (err: unknown) => {
          if (!isAbort(err)) setError(problemOf(err).message);
        },
      );
    }, 400);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [client, subject, body]);
  return (
    <section className="ga-templates__preview" aria-label="Preview">
      <h2>Preview</h2>
      {error ? <p className="ga-field__error" role="alert">{error}</p> : null}
      {preview ? (
        <>
          <p>
            <strong>{preview.subject}</strong>
          </p>
          <iframe className="ga-preview__frame" title="Email preview" sandbox="" srcDoc={preview.html} />
          <p className="ga-notice__meta">Shown with sample values.</p>
        </>
      ) : (
        <p className="ga-notice__meta">Write a subject and a message to see the email.</p>
      )}
    </section>
  );
}

type EditorProps = {
  template: TemplateOut | null;
  canSave: boolean;
  canArchive: boolean;
  onDirty: (dirty: boolean) => void;
  onSaved: (saved: TemplateOut) => void;
  onMove: () => void;
};

function TemplateEditor({ template, canSave, canArchive, onDirty, onSaved, onMove }: EditorProps) {
  const client = useNotificationsClient();
  const toast = useToast();
  const [d, setDraft] = useState<Draft>(draftOf(template));
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [placeholders, setPlaceholders] = useState<Placeholder[]>([]);
  const bodyRef = useRef<HTMLTextAreaElement>(null);
  const archived = template?.archived ?? false;
  const locked = !canSave || archived;

  function setD(next: Draft) {
    setDraft(next);
    onDirty(JSON.stringify(next) !== JSON.stringify(draftOf(template)));
  }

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

  async function save() {
    const found = templateProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    const body = { name: d.name.trim(), subject: d.subject.trim(), body: d.body };
    try {
      const saved = template
        ? await unwrap(editTemplateApiNotificationsTemplatesTemplateIdPut({ client, path: { template_id: template.id }, body: { ...body, version: template.version } }))
        : await unwrap(createTemplateApiNotificationsTemplatesPost({ client, body }));
      toast.show({ tone: "success", message: `${body.name} ${template ? "saved" : "added"}` });
      // The form stays open on the saved words, so the keyboard's place is kept.
      setDraft(draftOf(saved));
      onDirty(false);
      onSaved(saved);
    } catch (err) {
      const p = problemOf(err);
      setTopError(p.code === "version_conflict" ? "Someone saved this template after you opened it. Reload the page to see their changes." : p.message);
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
    <>
      <form
        aria-label={template ? template.name : "New template"}
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <FormErrors errors={errors} />
        {template ? (
          <p className="ga-notice__meta">
            {template.defaultKey ? "Shipped with GetAudits. " : ""}Last changed <When value={template.updatedAt} />
          </p>
        ) : null}
        <TextField id="template-name" label="Name" required disabled={locked} value={d.name} error={problems.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
        <TextField id="template-subject" label="Subject" required disabled={locked} value={d.subject} error={problems.subject} onChange={(e) => setD({ ...d, subject: e.target.value })} />
        <TextArea id="template-body" ref={bodyRef} label="Message" required disabled={locked} rows={10} value={d.body} error={problems.body} hint="Placeholders such as {{location}} are filled in when the email is sent." onChange={(e) => setD({ ...d, body: e.target.value })} />
        {placeholders.length && !locked ? (
          <fieldset className="ga-templates__insert">
            <legend>Insert a placeholder</legend>
            {placeholders.map((p) => (
              <Button key={p.key} size="sm" aria-label={`Insert ${p.label}`} onClick={() => insert(p.key)}>
                {p.label}
              </Button>
            ))}
          </fieldset>
        ) : null}
        {!locked || (template && canArchive) ? (
          <div className="ga-save-bar">
            {locked ? null : (
              <Button type="submit" loading={saving}>
                Save
              </Button>
            )}
            {template && canArchive ? (
              <Button aria-label={`${archived ? "Restore" : "Archive"} ${template.name}`} onClick={onMove}>
                {archived ? "Restore" : "Archive"}
              </Button>
            ) : null}
          </div>
        ) : null}
      </form>
      <LivePreview subject={d.subject} body={d.body} />
    </>
  );
}

/** Email templates (FR-006-32; 023): the list, the words being edited and the email they make. */
export function TemplatesPage() {
  const client = useNotificationsClient();
  const toast = useToast();
  const canCreate = useCan(SETTINGS.create);
  const canEdit = useCan(SETTINGS.edit);
  const canArchive = useCan(SETTINGS.archive);
  const [archived, setArchived] = useState(false);
  const [rows, setRows] = useState<TemplateOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  /** The template open in the editor; "new" for one not saved yet. */
  const [openId, setOpenId] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  /** Where the person wanted to go when unsaved changes stopped them. */
  const [leaving, setLeaving] = useState<(() => void) | null>(null);
  const [moving, setMoving] = useState<TemplateOut | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(listTemplatesApiNotificationsTemplatesGet({ client, signal: controller.signal, query: { archived } })).then(
      (r) => setRows(r.items),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, archived, attempt]);

  const creating = openId === "new";
  const open = creating ? null : (rows?.find((t) => t.id === openId) ?? rows?.[0] ?? null);

  function go(where: () => void) {
    const move = () => {
      setDirty(false);
      where();
    };
    if (dirty) setLeaving(() => move);
    else move();
  }

  async function confirmMove() {
    if (!moving) return;
    setBusy(true);
    try {
      const path = { template_id: moving.id };
      await unwrap(
        moving.archived
          ? restoreTemplateApiNotificationsTemplatesTemplateIdRestorePost({ client, path })
          : archiveTemplateApiNotificationsTemplatesTemplateIdArchivePost({ client, path }),
      );
      toast.show({ tone: "success", message: `${moving.name} ${moving.archived ? "restored" : "archived"}` });
      setDirty(false);
      setOpenId(null);
      setAttempt((n) => n + 1);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
      setMoving(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Email templates"
        description="The words around a report when it is sent."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => go(() => setOpenId("new"))}>
              Add template
            </Button>
          ) : null
        }
      />
      <div className="ga-toolbar">
        <ArchiveSwitch
          archived={archived}
          onChange={(on) =>
            go(() => {
              setRows(null);
              setOpenId(null);
              setArchived(on);
            })
          }
        />
      </div>
      {error ? (
        <ErrorPanel title="Could not load templates" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : rows === null ? (
        <Spinner label="Loading templates" />
      ) : rows.length === 0 && !creating ? (
        <EmptyState title={archived ? "No archived templates yet" : "No templates yet"} />
      ) : (
        <div className="ga-templates">
          <ul className="ga-templates__list" aria-label={archived ? "Archived templates" : "Active templates"}>
            {creating ? (
              <li>
                <button type="button" aria-current="true">
                  New template
                </button>
              </li>
            ) : null}
            {rows.map((t) => (
              <li key={t.id}>
                <button type="button" aria-current={t.id === open?.id ? "true" : undefined} onClick={() => (t.id === open?.id ? undefined : go(() => setOpenId(t.id)))}>
                  {t.name}
                </button>
              </li>
            ))}
          </ul>
          <TemplateEditor
            key={open ? open.id : "new"}
            template={open}
            canSave={open ? canEdit : canCreate}
            canArchive={canArchive}
            onDirty={setDirty}
            onSaved={(saved) => {
              setOpenId(saved.id);
              // Shown at once; the reload then puts the list in the service's order.
              setRows((was) => {
                const now = archived ? [] : (was ?? []);
                return now.some((t) => t.id === saved.id) ? now.map((t) => (t.id === saved.id ? saved : t)) : [...now, saved];
              });
              setArchived(false);
              setAttempt((n) => n + 1);
            }}
            onMove={() => setMoving(open)}
          />
        </div>
      )}
      <ConfirmDialog
        open={leaving !== null}
        title="Leave without saving?"
        message="Your changes to this template are lost."
        confirmLabel="Leave"
        tone="danger"
        onConfirm={() => {
          leaving?.();
          setLeaving(null);
        }}
        onCancel={() => setLeaving(null)}
      />
      {moving ? (
        <ConfirmDialog
          open
          title={`${moving.archived ? "Restore" : "Archive"} ${moving.name}?`}
          message={`${
            moving.archived
              ? "Distribution rules can choose it again."
              : "Distribution rules can no longer choose it. A template an active rule uses cannot be archived."
          }${dirty ? " Your unsaved changes to it are lost." : ""}`}
          confirmLabel={moving.archived ? "Restore" : "Archive"}
          tone={moving.archived ? "primary" : "danger"}
          busy={busy}
          onConfirm={() => void confirmMove()}
          onCancel={() => setMoving(null)}
        />
      ) : null}
    </>
  );
}
