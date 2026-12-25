import { useCan } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  Dialog,
  EmptyState,
  ErrorPanel,
  FormErrors,
  PageHeader,
  Spinner,
  Status,
  Switch,
  TextField,
  useToast,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import {
  createCategory,
  createTag,
  listCategories,
  renameCategory,
  renameTag,
  setCategoryArchived,
  setTagArchived,
  tagUsage,
  type CategoryOut,
  type TagOut,
  type TagUsage,
} from "./tagsApi";
import { listChecklists, useChecklistTagCounts, useFormsClient } from "../shared/checklists";

type Naming = { title: string; initial: string; hint?: string; save: (name: string) => Promise<unknown>; done: string };
type Archiving = { title: string; message: string; run: () => Promise<unknown>; done: string };

const COUNTS: { key: keyof TagOut["usage"]; one: string; many: string }[] = [
  { key: "locations", one: "location", many: "locations" },
  { key: "users", one: "user", many: "users" },
  { key: "departments", one: "department", many: "departments" },
];

/** Tags and categories (FR-002-33 to 36). Categories are cards; a count opens where a tag is used. */
export function TagsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.tag.create);
  const canEdit = useCan(ACTIONS.tag.edit);
  const canArchive = useCan(ACTIONS.tag.archive);
  const [archived, setArchived] = useState(false);
  const [cats, setCats] = useState<CategoryOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [naming, setNaming] = useState<Naming | null>(null);
  const [archiving, setArchiving] = useState<Archiving | null>(null);
  const [busy, setBusy] = useState(false);
  const [using, setUsing] = useState<TagOut | null>(null);
  const canSeeChecklists = useCan(ACTIONS.checklist.view);
  const checklistCounts = useChecklistTagCounts(canSeeChecklists);
  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    listCategories(client, archived, abort.signal)
      .then(setCats)
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(problemOf(err).message);
      });
    return () => abort.abort();
  }, [client, archived, version]);

  async function act(run: () => Promise<unknown>, message: string): Promise<void> {
    try {
      await run();
      toast.show({ message, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
  }

  const checklistsWith = (tag: TagOut) => checklistCounts.counts?.[tag.id] ?? 0;

  function tagButton(tag: TagOut) {
    const uses = COUNTS.reduce((n, c) => n + tag.usage[c.key], checklistsWith(tag));
    const more = checklistCounts.capped && checklistsWith(tag) > 0 ? "+" : "";
    return (
      <li key={tag.id}>
        <Button size="sm" onClick={() => setUsing(tag)}>
          <span className="ga-visually-hidden">
            {`Tag ${tag.name}, used ${uses}${more} ${uses === 1 ? "time" : "times"}${tag.status === 1 ? "" : ", archived"}`}
          </span>
          <span aria-hidden="true">{tag.name}</span>
          <span className="ga-tag-row__count" aria-hidden="true">
            {uses}
            {more}
          </span>
          {tag.status === 1 ? null : (
            <span aria-hidden="true">
              <Status>Archived</Status>
            </span>
          )}
        </Button>
      </li>
    );
  }

  function row(cat: CategoryOut) {
    const headingId = `tag-cat-${cat.id}`;
    const active = cat.status === 1;
    const kinds = [
      ...COUNTS.filter((c) => cat.tags.some((t) => t.usage[c.key] > 0)).map((c) => c.many),
      ...(cat.tags.some((t) => checklistsWith(t) > 0) ? ["checklists"] : []),
    ];
    return (
      <section key={cat.id} className="ga-tag-row" aria-labelledby={headingId}>
        <div>
          <h2 id={headingId}>{cat.name}</h2>
          <p className="ga-hint">{kinds.length ? `Used on ${kinds.join(", ").replace(/, ([^,]*)$/, " and $1")}` : "Not used yet"}</p>
          {active ? null : <Status>Archived</Status>}
          <div className="ga-tag-row__actions">
            {canEdit && active && !cat.isSystem ? (
              <Button
                size="sm"
                aria-label={`Rename category ${cat.name}`}
                onClick={() =>
                  setNaming({
                    title: `Rename category ${cat.name}`,
                    initial: cat.name,
                    hint: "Every tag in this category is renamed on the records that carry it.",
                    save: (name) => renameCategory(client, cat.id, name),
                    done: "Category renamed",
                  })
                }
              >
                Rename
              </Button>
            ) : null}
            {canArchive && !cat.isSystem && active ? (
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Archive category ${cat.name}`}
                onClick={() =>
                  setArchiving({
                    title: "Archive category?",
                    message: `Records keep the tags of ${cat.name}, but none of them can be applied while it is archived.`,
                    run: () => setCategoryArchived(client, cat.id, true),
                    done: "Category archived",
                  })
                }
              >
                Archive
              </Button>
            ) : null}
            {canArchive && !active ? (
              <Button
                size="sm"
                aria-label={`Restore category ${cat.name}`}
                onClick={() => void act(() => setCategoryArchived(client, cat.id, false), "Category restored")}
              >
                Restore
              </Button>
            ) : null}
          </div>
        </div>
        <ul className="ga-tag-row__tags" aria-label={`Tags in ${cat.name}`}>
          {cat.tags.map(tagButton)}
          {canCreate && active ? (
            <li>
              <Button
                size="sm"
                variant="ghost"
                className="ga-button--add"
                aria-label={`Add tag to ${cat.name}`}
                onClick={() =>
                  setNaming({
                    title: `Add tag to ${cat.name}`,
                    initial: "",
                    save: (name) => createTag(client, cat.id, name),
                    done: "Tag added",
                  })
                }
              >
                Add tag
              </Button>
            </li>
          ) : null}
        </ul>
      </section>
    );
  }

  /** What can be done to the tag that is open: rename, archive or restore. */
  function tagActions(tag: TagOut) {
    const active = tag.status === 1;
    const inActive = cats?.some((c) => c.status === 1 && c.tags.some((t) => t.id === tag.id));
    return (
      <>
        {canArchive && active ? (
          <Button
            variant="danger"
            aria-label={`Archive tag ${tag.name}`}
            onClick={() => {
              setUsing(null);
              setArchiving({
                title: "Archive tag?",
                message: `Records tagged ${tag.label} keep it, but it can no longer be applied. You can restore it later.`,
                run: () => setTagArchived(client, tag.id, true),
                done: "Tag archived",
              });
            }}
          >
            Archive
          </Button>
        ) : null}
        {canArchive && !active && inActive ? (
          <Button
            aria-label={`Restore tag ${tag.name}`}
            onClick={() => {
              setUsing(null);
              void act(() => setTagArchived(client, tag.id, false), "Tag restored");
            }}
          >
            Restore
          </Button>
        ) : null}
        {canEdit && active ? (
          <Button
            variant="primary"
            aria-label={`Rename tag ${tag.name}`}
            onClick={() => {
              setUsing(null);
              setNaming({
                title: `Rename tag ${tag.name}`,
                initial: tag.name,
                hint: "The new name shows on every record that carries this tag; the records stay the same.",
                save: (name) => renameTag(client, tag.id, name),
                done: "Tag renamed",
              });
            }}
          >
            Rename
          </Button>
        ) : null}
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Tags"
        description="One set of labels for locations, people, departments and checklists."
        actions={
          canCreate ? (
            <Button
              variant="primary"
              className="ga-button--add"
              onClick={() =>
                setNaming({ title: "New category", initial: "", save: (name) => createCategory(client, name), done: "Category added" })
              }
            >
              New category
            </Button>
          ) : undefined
        }
      />
      <Switch
        label="Status"
        options={[
          { value: "active", label: "Active" },
          { value: "all", label: "With archived" },
        ]}
        value={archived ? "all" : "active"}
        onChange={(v) => setArchived(v === "all")}
      />
      {error ? (
        <ErrorPanel title="Could not load tags" message={error} onRetry={reload} />
      ) : cats === null ? (
        <Spinner label="Loading tags" />
      ) : cats.length === 0 ? (
        <EmptyState title="No tag categories yet" />
      ) : (
        <div>{cats.map(row)}</div>
      )}
      {naming ? (
        <NameDialog
          naming={naming}
          onClose={() => setNaming(null)}
          onSaved={() => {
            toast.show({ message: naming.done, tone: "success" });
            setNaming(null);
            reload();
          }}
        />
      ) : null}
      {using ? <UsageDialog tag={using} withChecklists={canSeeChecklists} actions={tagActions(using)} onClose={() => setUsing(null)} /> : null}
      <ConfirmDialog
        open={archiving !== null}
        title={archiving?.title ?? ""}
        message={archiving?.message ?? ""}
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(archiving.run, archiving.done).finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}

function NameDialog({ naming, onClose, onSaved }: { naming: Naming; onClose: () => void; onSaved: () => void }) {
  const ids = useId();
  const formId = `tag-name-${ids}`;
  const [name, setName] = useState(naming.initial);
  const [saving, setSaving] = useState(false);
  const [fieldError, setFieldError] = useState<string | undefined>();
  const [errors, setErrors] = useState<{ message: string }[]>([]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const value = name.trim();
    if (!value || value.includes(":")) {
      setFieldError(value ? "Names cannot contain a colon" : "Enter a name");
      return;
    }
    setSaving(true);
    try {
      await naming.save(value);
      onSaved();
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_name" || problem.fieldErrors.name) {
        setFieldError(problem.fieldErrors.name ?? problem.message);
      } else {
        setErrors([{ message: problem.message }]);
      }
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title={naming.title}
      onClose={onClose}
      dismissDisabled={saving}
      size="sm"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            Save
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        {naming.hint ? <p className="ga-hint">{naming.hint}</p> : null}
        <TextField
          label="Name"
          required
          maxLength={50}
          value={name}
          error={fieldError}
          onChange={(e) => setName(e.target.value)}
        />
      </form>
    </Dialog>
  );
}

function UsageDialog({ tag, withChecklists, actions, onClose }: { tag: TagOut; withChecklists: boolean; actions: ReactNode; onClose: () => void }) {
  const client = usePlatformClient();
  const forms = useFormsClient();
  const [usage, setUsage] = useState<TagUsage | null>(null);
  const [checklists, setChecklists] = useState<{ names: string[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    tagUsage(client, tag.id)
      .then(setUsage)
      .catch((err: unknown) => setError(problemOf(err).message));
  }, [client, tag.id]);
  useEffect(() => {
    if (!withChecklists) return;
    const abort = new AbortController();
    listChecklists(forms, { tag: tag.id, size: 100 }, abort.signal).then(
      (page) => setChecklists({ names: page.items.map((c) => c.name), total: page.total }),
      () => undefined, // the platform usage still shows
    );
    return () => abort.abort();
  }, [forms, tag.id, withChecklists]);
  const groups: { key: keyof TagUsage; label: string }[] = [
    { key: "locations", label: "Locations" },
    { key: "users", label: "Users" },
    { key: "departments", label: "Departments" },
  ];
  return (
    <Dialog open title={`Where ${tag.label} is used`} onClose={onClose} size="md" footer={
        <>
          <Button onClick={onClose}>Close</Button>
          {actions}
        </>
      }>
      {error ? (
        <ErrorPanel title="Could not load where this tag is used" message={error} />
      ) : usage === null ? (
        <Spinner label="Loading" />
      ) : groups.every((g) => usage[g.key].length === 0) && (!withChecklists || checklists?.total === 0) ? (
        <p>No record carries this tag yet.</p>
      ) : (
        groups
          .filter((g) => usage[g.key].length > 0)
          .map((g) => (
            <section key={g.key} aria-label={g.label}>
              <h3>{g.label}</h3>
              <ul>
                {usage[g.key].map((item) => (
                  <li key={item.id}>{item.name}</li>
                ))}
              </ul>
            </section>
          ))
      )}
      {checklists && checklists.total > 0 ? (
        <section aria-label="Checklists">
          <h3>Checklists</h3>
          <ul>
            {checklists.names.map((name, i) => (
              <li key={`${name}-${i}`}>{name}</li>
            ))}
          </ul>
          {checklists.total > checklists.names.length ? <p className="ga-hint">Showing the first {checklists.names.length}.</p> : null}
        </section>
      ) : null}
    </Dialog>
  );
}
