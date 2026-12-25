import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { Button, Dialog, FormErrors, SearchBox, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useId, useState, type FormEvent } from "react";
import { useFormsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { listVersionsApiFormsChecklistsChecklistIdVersionsGet, publishApiFormsChecklistsChecklistIdPublishPost } from "../api/generated/forms/sdk.gen";
import "../forms.css";
import { countsOf, DEFAULT_TEMPLATE_QUERY, listTemplates, STANDARD_NOTE, useTemplate, type TemplateCard } from "./templatesApi";

type Found = { items: TemplateCard[]; total: number };

/**
 * Add a checklist from another screen (024 FR-024-05): choose a ready made template, name it, and
 * it is made and published at once. Exposed as `forms/AddChecklist`.
 */
export default function AddChecklist({ onClose, onAdded }: AddDialogProps) {
  const client = useFormsClient();
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const formId = `add-checklist-${ids}`;
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<TemplateCard | null>(null);
  const [name, setName] = useState("");
  const [named, setNamed] = useState(false);
  // Made but not published yet: trying again publishes it rather than making a second one.
  const [made, setMade] = useState<{ id: string; name: string } | null>(null);
  const [nameError, setNameError] = useState<string | undefined>();
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    listTemplates(client, { ...DEFAULT_TEMPLATE_QUERY, search }, abort.signal).then(
      (page) => {
        setFound({ items: page.items, total: page.total });
        // What is chosen is always on show.
        setChosen((c) => (c && page.items.some((t) => t.id === c.id) ? c : null));
      },
      (err: unknown) => {
        if (!isAbort(err)) setLoadError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, search]);

  function choose(t: TemplateCard) {
    setChosen(t);
    setErrors([]);
    // The template's name until the person types their own.
    if (!named) setName(t.name);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const missingName = !name.trim();
    setNameError(missingName ? "Enter a name" : undefined);
    setErrors(chosen || made ? [] : [{ message: "Choose a template" }]);
    if (missingName || (!chosen && !made)) return;
    setSaving(true);
    try {
      let item = made;
      if (!item && chosen) {
        const out = await useTemplate(client, chosen.id, { name: name.trim(), description: chosen.description, tagIds: [], departmentIds: [] });
        item = { id: out.id, name: out.name };
        setMade(item);
      }
      if (!item) return;
      const path = { checklist_id: item.id };
      await unwrap(publishApiFormsChecklistsChecklistIdPublishPost({ client, path, body: {} }));
      // Newest first. A form that needs no version still gets the checklist if this read fails.
      const versionId = await unwrap(listVersionsApiFormsChecklistsChecklistIdVersionsGet({ client, path })).then((v) => v[0]?.id, () => undefined);
      onAdded({ ...item, detail: versionId ? { versionId } : undefined });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_name" || problem.fieldErrors.name) setNameError(problem.fieldErrors.name ?? problem.message);
      else setErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title="Add checklist"
      description="Start from a ready made template. It is published straight away, and you can change it later in the checklist builder."
      onClose={onClose}
      dismissDisabled={saving}
      size="lg"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {saving ? "Adding" : made ? "Publish checklist" : "Add checklist"}
          </Button>
        </>
      }
    >
      <SearchBox label="Search templates" onSearch={setSearch} />
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        <fieldset className="ga-add-checklist" disabled={made !== null}>
          <legend>Template (required)</legend>
          {loadError ? (
            <p className="ga-field__error" role="alert">
              Could not load the templates. {loadError}
            </p>
          ) : found === null ? (
            <Spinner label="Loading templates" />
          ) : found.items.length === 0 ? (
            <p>No template matches the search.</p>
          ) : (
            <ul className="ga-add-checklist__list">
              {found.items.map((t) => (
                <li key={t.id}>
                  <label>
                    <input type="radio" name={`template-${ids}`} checked={chosen?.id === t.id} onChange={() => choose(t)} />
                    <span>
                      <strong>{t.name}</strong> <span className="ga-sub">{countsOf(t)}</span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
          {found && found.total > found.items.length ? (
            <p className="ga-hint">{`Showing ${found.items.length} of ${found.total}. Search to find another.`}</p>
          ) : null}
        </fieldset>
        {chosen?.standardNamed ? <p className="ga-hint">{STANDARD_NOTE}</p> : null}
        <TextField
          label="Checklist name"
          required
          maxLength={200}
          value={name}
          error={nameError}
          disabled={made !== null}
          onChange={(e) => {
            setName(e.target.value);
            setNamed(true);
          }}
        />
        <p className="ga-hint">
          Need your own questions?{" "}
          <a href="/forms" target="_blank" rel="noreferrer">
            Open the checklist builder (new tab)
          </a>
        </p>
      </form>
    </Dialog>
  );
}
