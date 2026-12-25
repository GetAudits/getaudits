import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { Button, Dialog, ErrorPanel, FormErrors, SelectField, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import "../configuration.css";
import { createCategory, createTag, listCategories } from "../tags/tagsApi";

const NEW = "new";
type Category = { id: string; name: string };
type Errors = Partial<Record<"category" | "newCategory" | "name", string>>;

/**
 * Add a tag from another screen (024): its category, chosen or new, and its name. Hands back the
 * label every tag list shows, `Category: Tag`.
 */
export default function AddTag({ initialName = "", onClose, onAdded }: AddDialogProps & { initialName?: string }) {
  const client = usePlatformClient();
  const formId = `add-tag-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  // Typed the way lists show it, `Category: Tag`, both halves are kept.
  const colon = initialName.indexOf(":");
  const typedCategory = colon > 0 ? initialName.slice(0, colon).trim() : "";
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [categoryId, setCategoryId] = useState("");
  const [newCategory, setNewCategory] = useState(typedCategory);
  const [name, setName] = useState(initialName.slice(typedCategory ? colon + 1 : 0).trim());
  const [errors, setErrors] = useState<Errors>({});
  const [formErrors, setFormErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    listCategories(client, false, abort.signal).then(
      (list) => {
        setCategories(list.map((c) => ({ id: c.id, name: c.name })));
        const same = list.find((c) => c.name.toLowerCase() === typedCategory.toLowerCase());
        setCategoryId(same?.id ?? (typedCategory || list.length === 0 ? NEW : list.length === 1 ? list[0]!.id : ""));
      },
      (err: unknown) => {
        if (!isAbort(err)) setLoadError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, typedCategory, attempt]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const making = categoryId === NEW;
    const found: Errors = {};
    if (!categoryId) found.category = "Choose a category";
    if (making && !newCategory.trim()) found.newCategory = "Enter a category name";
    if (!name.trim()) found.name = "Enter a tag name";
    setErrors(found);
    setFormErrors([]);
    if (Object.keys(found).length) return;
    setSaving(true);
    let step: "newCategory" | "name" = "newCategory";
    try {
      let category = categories?.find((c) => c.id === categoryId);
      if (!category) {
        const made = await createCategory(client, newCategory.trim());
        category = { id: made.id, name: made.name };
        // If the tag is refused, trying again uses this category rather than making a second one.
        setCategories((list) => [...(list ?? []), { id: made.id, name: made.name }]);
        setCategoryId(made.id);
      }
      step = "name";
      const tag = await createTag(client, category.id, name.trim());
      onAdded({ id: tag.id, name: `${category.name}: ${tag.name}` });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.status === 409) setErrors({ [step]: problem.message });
      else setFormErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title="Add tag"
      description="Everyone in your organisation can use it."
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving || categories === null}>
            Create tag
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={(e) => void submit(e)} noValidate>
        <FormErrors errors={formErrors} />
        <TextField label="Tag name" required maxLength={100} value={name} error={errors.name} onChange={(e) => setName(e.target.value)} />
        {loadError ? (
          <ErrorPanel title="Could not load the tag categories" message={loadError} onRetry={() => setAttempt((n) => n + 1)} />
        ) : categories === null ? (
          <Spinner label="Loading tag categories" />
        ) : (
          <>
            {categories.length > 0 ? (
              <SelectField
                label="Category"
                required
                placeholder="Choose a category"
                value={categoryId}
                error={errors.category}
                options={[...categories.map((c) => ({ value: c.id, label: c.name })), { value: NEW, label: "New category" }]}
                onChange={(e) => setCategoryId(e.target.value)}
              />
            ) : null}
            {categoryId === NEW ? (
              <TextField
                label="New category name"
                required
                maxLength={100}
                hint="Groups similar tags, for example Region or Risk."
                value={newCategory}
                error={errors.newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
              />
            ) : null}
          </>
        )}
      </form>
    </Dialog>
  );
}
