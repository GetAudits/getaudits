import { useCan } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  ConfirmDialog,
  Dialog,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterSelect,
  SearchBox,
  SelectField,
  SidePanel,
  Spinner,
  TextField,
  useToast,
} from "@getaudits/ui-kit";
import { ReorderList } from "@getaudits/ui-parts/reorder";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { ActionMenu } from "./ActionMenu";
import { useFormsClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { getChecklistApiFormsChecklistsChecklistIdGet } from "../api/generated/forms/sdk.gen";
import type { ProblemOut } from "../api/generated/forms/types.gen";
import { ACTIONS } from "../features";
import { ChecklistDetailsDialog } from "../library/ChecklistDetailsDialog";
import { STATUS_LABEL, updateChecklist, type ChecklistIn, type ChecklistOut } from "../library/checklistsApi";
import { TYPE_NAMES } from "../shared/ChecklistContent";
import { useLookups } from "../shared/useLookups";
import {
  addPage,
  addQuestion,
  addSection,
  addSubsection,
  allQuestions,
  containerOf,
  containers,
  dependentsOf,
  duplicateQuestion,
  filterQuestions,
  findQuestion,
  moveContainer,
  movePage,
  moveQuestion,
  questionLabel,
  removeContainer,
  removePage,
  removeQuestions,
  replaceQuestion,
  setKind,
  takenRoles,
  updateContainer,
  updatePage,
  type Content,
  type MoveResult,
  type Question,
  type QuestionFilter,
  type Section,
} from "./model";
import { useFavourites, useFieldTypes, type FieldTypes } from "./fields/api";
import { fromFavourite, fromPreset, newQuestion } from "./fields/edit";
import { FieldDialog, QuestionPanel, type QuestionExtras } from "./fields/FieldDialog";
import { pictureApi } from "./fields/pictures";
import { useChecklistPicks } from "./useChecklistPicks";
import { Palette } from "./fields/Palette";
import { BulkBar } from "./BulkBar";
import { Lifecycle } from "./Lifecycle";
import { Outline } from "./Outline";
import { SectionView, type SectionActions } from "./SectionView";
import { AUTOSAVE_DELAY_MS, useDraft, type SaveStatus } from "./useDraft";

type Props = {
  /** Where "Back" goes, for example "/forms/". */
  libraryPath: string;
  /** Milliseconds after the last change before saving; tests shorten it. */
  autosaveDelay?: number;
};

const SAVE_TEXT: Record<SaveStatus, string> = {
  saved: "Saved",
  dirty: "Not saved yet",
  saving: "Saving",
  error: "Not saved",
  stale: "Not saved",
};

/** Used when the field types have not loaded: answers can still be edited, without presets. */
const FALLBACK_TYPES: FieldTypes = { types: [], presets: [], colours: ["green", "red", "amber", "blue", "purple", "grey"] };

type Removal = { kind: "question" | "section" | "sub-section" | "page"; id: string; name: string };

/** The checklist name as a form, opened from "Rename checklist" in the More menu (018 T7). */
function InlineName({ checklist, onSave, onDone }: { checklist: ChecklistOut; onSave: (name: string) => Promise<void>; onDone: () => void }) {
  const [name, setName] = useState(checklist.name);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const setEditing = (on: boolean) => {
    if (!on) onDone();
  };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Enter a name");
      return;
    }
    setBusy(true);
    try {
      await onSave(name.trim());
      setEditing(false);
      setError(undefined);
    } catch (err) {
      setError(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="ga-builder__rename ga-builder__rename--inline" onSubmit={submit} onKeyDown={(e) => e.key === "Escape" && setEditing(false)}>
      <TextField label="Checklist name" value={name} maxLength={200} error={error} onChange={(e) => setName(e.target.value)} autoFocus />
      <div className="ga-actions">
        <Button type="submit" variant="primary" size="sm" loading={busy}>
          Save name
        </Button>
        <Button size="sm" onClick={() => setEditing(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function PageTitle({ title, editable, onSave }: { title: string; editable: boolean; onSave: (title: string) => void }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(title);
  if (editing) {
    return (
      <form
        className="ga-builder__rename ga-builder__rename--inline"
        onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
        onSubmit={(e) => {
          e.preventDefault();
          onSave(value.trim());
          setEditing(false);
        }}
      >
        <TextField label="Page title" value={value} maxLength={200} onChange={(e) => setValue(e.target.value)} autoFocus />
        <div className="ga-actions">
          <Button type="submit" variant="primary" size="sm">
            Save page
          </Button>
          <Button size="sm" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        </div>
      </form>
    );
  }
  return (
    <div className="ga-builder__page-head">
      <h2>{title || "Untitled page"}</h2>
      {editable && (
        <Button size="sm" variant="ghost" onClick={() => (setValue(title), setEditing(true))} aria-label="Rename page">
          Rename
        </Button>
      )}
    </div>
  );
}

/** The template builder for one checklist's draft (003 T13 to T15). */
export function BuilderPage({ libraryPath, autosaveDelay = AUTOSAVE_DELAY_MS }: Props) {
  const checklistId = useParams().id ?? "";
  const client = useFormsClient();
  const toast = useToast();
  const lookups = useLookups();
  const canEdit = useCan(ACTIONS.edit);
  const canArchive = useCan(ACTIONS.archive);
  const [checklist, setChecklist] = useState<ChecklistOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoadError(null);
    unwrap(getChecklistApiFormsChecklistsChecklistIdGet({ client, signal: controller.signal, path: { checklist_id: checklistId } }))
      .then(setChecklist)
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setLoadError(problemOf(err).message);
      });
    return () => controller.abort();
  }, [client, checklistId]);

  const editable = canEdit && checklist !== null && !checklist.archived;
  const draft = useDraft(client, checklistId, editable, autosaveDelay);
  // 019: picture storage, people and roles to email, and tags for the question settings.
  const picks = useChecklistPicks(editable);
  const pictures = useMemo(() => pictureApi(client, checklistId), [client, checklistId]);
  const extras: QuestionExtras = useMemo(() => ({ pictures, picks, tags: lookups.tags, onTagAdded: lookups.reload }), [pictures, picks, lookups.tags, lookups.reload]);
  const content = draft.state.phase === "ready" ? draft.state.content : null;

  const [pageId, setPageId] = useState("");
  const [filter, setFilter] = useState<QuestionFilter>({});
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const [removal, setRemoval] = useState<Removal | null>(null);
  const [moving, setMoving] = useState<string | null>(null);
  const [moveTarget, setMoveTarget] = useState("");
  const [editingDetails, setEditingDetails] = useState(false);
  const [paletteFor, setPaletteFor] = useState<{ containerId: string; title: string } | null>(null);
  const [fieldEdit, setFieldEdit] = useState<{ mode: "add" | "edit"; containerId: string; question: Question } | null>(null);
  const fieldTypes = useFieldTypes(client, editable);
  const favourites = useFavourites(client, editable);
  const [selecting, setSelecting] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  // The pane open as a sheet on a phone (018 FR-018-14); focus returns to its button on close.
  const [pane, setPane] = useState<"outline" | "settings" | null>(null);
  const [renaming, setRenaming] = useState(false);
  const outlineButton = useRef<HTMLButtonElement>(null);
  const settingsButton = useRef<HTMLButtonElement>(null);
  const closePane = (which: "outline" | "settings") => {
    setPane(null);
    (which === "outline" ? outlineButton : settingsButton).current?.focus();
  };
  // An opened sheet takes focus, on its close button (CodeAnt review, PR #573).
  useEffect(() => {
    if (pane) document.querySelector<HTMLElement>(`.ga-builder__${pane}.is-open .ga-side-panel__close`)?.focus();
  }, [pane]);
  const [focusTarget, setFocusTarget] = useState<string | null>(null);

  // After a dialog closes (and returns focus to its opener), move focus to the question shown.
  useEffect(() => {
    if (!focusTarget) return;
    document.getElementById(`question-${focusTarget}`)?.focus();
    setFocusTarget(null);
  }, [focusTarget]);

  const page = content ? (content.pages.find((p) => p.id === pageId) ?? content.pages[0]) : undefined;
  const matches = useMemo(() => (content ? filterQuestions(content, filter) : null), [content, filter]);

  /** Apply a move; a refused move leaves the content alone and says why. */
  const applyMove = useCallback(
    (move: (c: Content) => MoveResult) =>
      draft.edit((c) => {
        const result = move(c);
        if ("error" in result) {
          setNotice(result.error);
          return c;
        }
        setNotice(null);
        return result.content;
      }),
    [draft],
  );

  const actions: SectionActions = useMemo(
    () => ({
      rename: (id, change) => draft.edit((c) => updateContainer(c, id, change)),
      addSubsection: (id) => draft.edit((c) => addSubsection(c, id)),
      remove: (id) => {
        if (!content) return;
        const placed = containerOf(content, id);
        if (!placed) return;
        const kind = placed.parent ? "sub-section" : "section";
        setRemoval({ kind, id, name: placed.container.title?.trim() || `Untitled ${kind}` });
      },
      moveSubsection: (sectionId, from, to) => applyMove((c) => moveContainer(c, sectionId, from, to)),
      moveQuestion: (containerId, from, to) =>
        applyMove((c) => {
          const box = containerOf(c, containerId)?.container;
          const q = box?.questions?.[from];
          return q ? moveQuestion(c, q.id, containerId, to) : { content: c };
        }),
      addQuestion: (containerId, title) => setPaletteFor({ containerId, title }),
      selecting,
      tagLabel: lookups.tagLabel,
      isSelected: (id) => selected.has(id),
      toggleSelected: (id) =>
        setSelected((set) => {
          const next = new Set(set);
          if (next.has(id)) next.delete(id);
          else next.add(id);
          return next;
        }),
      toggle: (id) =>
        setCollapsed((set) => {
          const next = new Set(set);
          if (next.has(id)) next.delete(id);
          else next.add(id);
          return next;
        }),
      question: {
        edit: (id) => {
          const found = content ? findQuestion(content, id) : null;
          if (found) setFieldEdit({ mode: "edit", containerId: found.containerId, question: found.question });
        },
        duplicate: (id) => draft.edit((c) => duplicateQuestion(c, id)),
        moveTo: (id) => {
          setMoving(id);
          setMoveTarget(content ? (findQuestion(content, id)?.containerId ?? "") : "");
        },
        remove: (id) => {
          const q = content ? findQuestion(content, id)?.question : undefined;
          if (q) setRemoval({ kind: "question", id, name: questionLabel(q) });
        },
      },
    }),
    [draft, applyMove, content, selecting, selected, lookups.tagLabel],
  );

  if (loadError) {
    return <EmptyState title="Checklist not available" description={loadError} action={<Link data-back to={libraryPath}>Back to the checklist builder</Link>} />;
  }
  if (draft.state.phase === "failed") {
    return <ErrorPanel title="The draft could not be loaded" message={draft.state.message} onRetry={draft.reload} />;
  }
  if (!checklist || !content || !page) return <Spinner label="Loading checklist" />;

  const status = checklist.status === "published" && draft.saved > 0 ? "changes" : checklist.status;
  const total = allQuestions(content).length;
  const filtering = matches !== null;
  const dependents = removal && content ? dependentsOf(content, [removal.id]) : [];

  const saveDetails = async (body: ChecklistIn) => {
    const out = await updateChecklist(client, checklist.id, body);
    setChecklist(out);
  };

  const confirmRemoval = () => {
    if (!removal) return;
    if (removal.kind === "question") draft.edit((c) => removeQuestions(c, [removal.id]));
    else if (removal.kind === "page") draft.edit((c) => removePage(c, removal.id));
    else draft.edit((c) => removeContainer(c, removal.id));
    setRemoval(null);
  };

  const sectionOptions = containers(content).map((c) => ({ value: c.id, label: c.label }));

  const showProblem = (p: ProblemOut) => {
    setFilter({});
    if (p.pageId) setPageId(p.pageId);
    if (p.sectionId) {
      const placed = containerOf(content, p.sectionId);
      setCollapsed((set) => {
        const next = new Set(set);
        next.delete(p.sectionId!);
        if (placed?.parent) next.delete(placed.parent.id);
        return next;
      });
    }
    if (p.questionId) setFocusTarget(p.questionId);
  };

  /** Questions before this one in reading order: the only ones its condition may use. */
  const earlierThan = (containerId: string, question: Question, mode: "add" | "edit") => {
    const all = allQuestions(mode === "add" ? addQuestion(content, containerId, question) : content);
    const at = all.findIndex((q) => q.id === question.id);
    return at < 0 ? [] : all.slice(0, at);
  };
  const existing = new Set(allQuestions(content).map((q) => q.id));
  const selectedIds = [...selected].filter((id) => existing.has(id));

  return (
    <div className="ga-builder">
      <header className="ga-builder__header">
        {/* One bar: the name and its state on the left, the checklist actions on the right (018 T7). */}
        <div className="ga-builder__bar">
          <div className="ga-builder__title-row">
            {renaming && editable ? (
              <InlineName
                key={checklist.name}
                checklist={checklist}
                onDone={() => setRenaming(false)}
                onSave={(name) => saveDetails({ name, description: checklist.description, tagIds: checklist.tagIds, departmentIds: checklist.departmentIds })}
              />
            ) : (
              <h1>{checklist.name}</h1>
            )}
            <span className={status === "draft" ? "ga-forms-badge" : "ga-forms-badge ga-forms-badge--published"}>{STATUS_LABEL[status]}</span>
            {/* Until a person saves an edit or publishes it (FR-010-07); the service clears the flag. */}
            {checklist.aiDrafted && draft.saved === 0 ? <span className="ga-forms-badge ga-forms-badge--ai">AI draft</span> : null}
            <p className="ga-builder__save" role="status" aria-label="Save status">
              {editable ? SAVE_TEXT[draft.status] : ""}
            </p>
          </div>
          <Lifecycle
            client={client}
            checklist={checklist}
            onChecklist={setChecklist}
            draft={draft}
            content={content}
            editable={editable}
            canArchive={canArchive}
            onShowProblem={showProblem}
            onNotice={setNotice}
            onRename={editable ? () => setRenaming(true) : undefined}
          />
        </div>
        {!canEdit && <p className="ga-builder__readonly">You can view this checklist but not change it.</p>}
        {canEdit && checklist.archived && <p className="ga-builder__readonly">This checklist is archived. Restore it to change it.</p>}
        {(draft.status === "stale" || draft.status === "error") && (
          <div role="alert" className="ga-builder__alert">
            <span>Not saved. {draft.error}</span>
            {draft.status === "stale" ? (
              <Button size="sm" onClick={draft.reload}>
                Reload
              </Button>
            ) : (
              <Button size="sm" onClick={draft.flush}>
                Try again
              </Button>
            )}
          </div>
        )}
        {notice && (
          <div role="alert" className="ga-builder__alert">
            <span>{notice}</span>
            <Button size="sm" variant="ghost" onClick={() => setNotice(null)}>
              Dismiss
            </Button>
          </div>
        )}
      </header>

      {/* Find questions in one toolbar to the screen standards (018 T7): search, type, More filters
          for the rarer ones, and a View menu; applied filters show as chips. */}
      <FilterBar
        label="Find questions"
        search={<SearchBox label="Search questions" onSearch={(search) => setFilter((f) => ({ ...f, search }))} />}
        chips={[
          ...(filter.type ? [{ key: "type", label: `Field type: ${TYPE_NAMES[filter.type as keyof typeof TYPE_NAMES] ?? filter.type}`, onRemove: () => setFilter((f) => ({ ...f, type: undefined })) }] : []),
          ...(filter.mandatory ? [{ key: "mandatory", label: "Mandatory only", onRemove: () => setFilter((f) => ({ ...f, mandatory: false })) }] : []),
          ...(filter.failed ? [{ key: "failed", label: "Has failed answers", onRemove: () => setFilter((f) => ({ ...f, failed: false })) }] : []),
          ...(filter.tag ? [{ key: "tag", label: `Tag: ${lookups.tagLabel(filter.tag)}`, onRemove: () => setFilter((f) => ({ ...f, tag: undefined })) }] : []),
          ...(filter.hideDisabled ? [{ key: "off", label: "Disabled questions hidden", onRemove: () => setFilter((f) => ({ ...f, hideDisabled: false })) }] : []),
        ]}
        onClear={() => setFilter((f) => ({ search: f.search }))}
        moreCount={(filter.mandatory ? 1 : 0) + (filter.failed ? 1 : 0)}
        more={
          <>
            <Checkbox label="Mandatory only" checked={filter.mandatory ?? false} onChange={(e) => {
              const on = e.target.checked;
              setFilter((f) => ({ ...f, mandatory: on }));
            }} />
            <Checkbox label="Has failed answers" checked={filter.failed ?? false} onChange={(e) => {
              const on = e.target.checked;
              setFilter((f) => ({ ...f, failed: on }));
            }} />
          </>
        }
      >
        <FilterSelect
          label="Field type"
          value={filter.type ?? ""}
          placeholder="Any type"
          options={Object.entries(TYPE_NAMES).map(([value, label]) => ({ value, label }))}
          onChange={(e) => {
            const typed = e.target.value;
            setFilter((f) => ({ ...f, type: typed || undefined }));
          }}
        />
        {lookups.tags.length > 0 && (
          <FilterSelect
            label="Tag"
            value={filter.tag ?? ""}
            placeholder="Any tag"
            options={lookups.tags.map((t) => ({ value: t.id, label: t.label }))}
            onChange={(e) => {
              const typed = e.target.value;
              setFilter((f) => ({ ...f, tag: typed || undefined }));
            }}
          />
        )}
        <ActionMenu
          label="View"
          buttonLabel="View options"
          align="start"
          items={[
            { label: "Expand all", onSelect: () => setCollapsed(new Set()) },
            { label: "Collapse all", onSelect: () => setCollapsed(new Set(containers(content).map((c) => c.id))) },
            filter.hideDisabled
              ? { label: "Show disabled questions", onSelect: () => setFilter((f) => ({ ...f, hideDisabled: false })) }
              : { label: "Hide disabled questions", onSelect: () => setFilter((f) => ({ ...f, hideDisabled: true })) },
            ...(editable && !selecting ? [{ label: "Select questions", onSelect: () => setSelecting(true) }] : []),
          ]}
        />
      </FilterBar>
      {editable && selecting && (
        <BulkBar
          content={content}
          selected={selectedIds}
          edit={draft.edit}
          applyMove={applyMove}
          onClear={() => setSelected(new Set())}
          onDone={() => {
            setSelecting(false);
            setSelected(new Set());
          }}
        />
      )}
      {filtering && (
        <p className="ga-forms-card__meta">
          {`Showing ${matches.size} of ${total} questions. Clear the search and filters to move questions.`}
        </p>
      )}

      {/* Below 48rem the canvas shows alone; these open the outline and settings as sheets. */}
      <div className="ga-builder__panes" role="group" aria-label="Builder panes">
        <Button ref={outlineButton} size="sm" aria-expanded={pane === "outline"} onClick={() => setPane((p) => (p === "outline" ? null : "outline"))}>
          Outline
        </Button>
        <Button ref={settingsButton} size="sm" aria-expanded={pane === "settings"} onClick={() => setPane((p) => (p === "settings" ? null : "settings"))}>
          Settings
        </Button>
      </div>

      <div className="ga-builder__layout">
        <Outline
          open={pane === "outline"}
          onClose={() => closePane("outline")}
          pages={content.pages}
          selectedId={page.id}
          onSelect={(id) => {
            setPageId(id);
            if (pane === "outline") closePane("outline");
          }}
          matches={matches}
          editable={editable}
          onMove={(from, to) => applyMove((c) => movePage(c, from, to))}
          onAdd={() => {
            const next = addPage(content);
            draft.edit(() => next);
            setPageId(next.pages[next.pages.length - 1]!.id);
          }}
        />

        <section className="ga-builder__main" aria-label="Page editor">
          <PageTitle key={page.id} title={page.title ?? ""} editable={editable} onSave={(title) => draft.edit((c) => updatePage(c, page.id, { title }))} />
          {editable && content.pages.length > 1 && (
            <Button size="sm" variant="danger" onClick={() => setRemoval({ kind: "page", id: page.id, name: page.title?.trim() || "Untitled page" })}>
              Remove page
            </Button>
          )}
          {(page.sections ?? []).length === 0 ? (
            <p className="ga-forms-card__meta">This page has no sections yet.</p>
          ) : (
            <SectionsList
              content={content}
              pageId={page.id}
              pageTitle={page.title?.trim() || "Untitled page"}
              editable={editable}
              reorderable={!filtering}
              collapsed={collapsed}
              matches={matches}
              actions={actions}
              onMove={(from, to) => applyMove((c) => moveContainer(c, page.id, from, to))}
            />
          )}
          {editable && (
            <Button size="sm" onClick={() => draft.edit((c) => addSection(c, page.id))}>
              Add section
            </Button>
          )}
        </section>

        {fieldEdit?.mode === "edit" ? (
          <QuestionPanel
            key={fieldEdit.question.id}
            question={fieldEdit.question}
            earlier={earlierThan(fieldEdit.containerId, fieldEdit.question, "edit")}
            scoring={content.scoring !== false}
            fieldTypes={fieldTypes.data ?? FALLBACK_TYPES}
            incidentRolesTaken={content.kind === "incident" ? takenRoles(content, fieldEdit.question.id) : undefined}
            extras={extras}
            onClose={() => setFieldEdit(null)}
            onSave={(question) => draft.edit((c) => replaceQuestion(c, question))}
            onSaveFavourite={async (name, fieldType, settings) => {
              await favourites.create(name, fieldType, settings);
              toast.show({ message: `Saved "${name}" as a favourite`, tone: "success" });
            }}
          />
        ) : (
        <SidePanel
          title="Settings"
          className={pane === "settings" ? "ga-builder__settings is-open" : "ga-builder__settings"}
          onClose={pane === "settings" ? () => closePane("settings") : undefined}
          modal={pane === "settings"}
        >
          <SelectField
            label="Checklist kind"
            hint={
              content.kind === "incident"
                ? "Its audits are incidents. Mark a single choice or dropdown question as the Category before publishing. Changing back to Audit removes the roles."
                : "Changing to Incident lets questions carry incident roles."
            }
            value={content.kind === "incident" ? "incident" : "audit"}
            disabled={!editable}
            options={[
              { value: "audit", label: "Audit" },
              { value: "incident", label: "Incident" },
            ]}
            onChange={(e) => {
              const kind = e.target.value === "incident" ? "incident" : "audit";
              draft.edit((c) => setKind(c, kind));
            }}
          />
          <SelectField
            label="Person seen"
            hint="Starting an audit asks who was seen, from the people seen at that location. It shows on the audit, the report and in analytics."
            value={content.personSeen ?? "off"}
            disabled={!editable}
            options={[
              { value: "off", label: "Do not ask" },
              { value: "optional", label: "Ask, optional" },
              { value: "required", label: "Ask, required" },
            ]}
            onChange={(e) => {
              const personSeen = e.target.value as "off" | "optional" | "required";
              draft.edit((c) => ({ ...c, personSeen }));
            }}
          />
          <dl className="ga-details">
            <dt>Description</dt>
            <dd>{checklist.description || "No description"}</dd>
            <dt>Tags</dt>
            <dd>{checklist.tagIds.length ? checklist.tagIds.map(lookups.tagLabel).join(", ") : "None"}</dd>
            <dt>Departments</dt>
            <dd>{checklist.departmentIds.length ? checklist.departmentIds.map(lookups.departmentLabel).join(", ") : "None"}</dd>
          </dl>
          {editable && (
            <Button size="sm" onClick={() => setEditingDetails(true)}>
              Edit details
            </Button>
          )}
          <Checkbox
            label="Scoring"
            hint="Answers carry scores and the audit shows a total."
            checked={content.scoring !== false}
            disabled={!editable}
            onChange={(e) => {
              const scoring = e.target.checked;
              draft.edit((c) => ({ ...c, scoring }));
            }}
          />
        </SidePanel>
        )}
      </div>

      <ConfirmDialog
        open={removal !== null}
        title={removal ? `Remove ${removal.kind}?` : ""}
        tone="danger"
        confirmLabel="Remove"
        message={
          removal ? (
            <>
              <p>{`"${removal.name}" and everything in it will be removed from the draft.`}</p>
              {dependents.length > 0 && (
                <p>
                  {`These questions depend on it; their conditions will be cleared so they always show: ${dependents.map(questionLabel).join(", ")}.`}
                </p>
              )}
            </>
          ) : null
        }
        onCancel={() => setRemoval(null)}
        onConfirm={confirmRemoval}
      />

      <Dialog
        open={moving !== null}
        title="Move question"
        onClose={() => setMoving(null)}
        footer={
          <div className="ga-actions">
            <Button
              variant="primary"
              onClick={() => {
                const id = moving;
                setMoving(null);
                if (id && moveTarget) applyMove((c) => moveQuestion(c, id, moveTarget, Number.MAX_SAFE_INTEGER));
              }}
            >
              Move
            </Button>
            <Button onClick={() => setMoving(null)}>Cancel</Button>
          </div>
        }
      >
        <SelectField label="Section" hint="The question goes to the end of the section." value={moveTarget} options={sectionOptions} onChange={(e) => setMoveTarget(e.target.value)} />
      </Dialog>

      {paletteFor && (
        <Palette
          sectionTitle={paletteFor.title}
          fieldTypes={fieldTypes}
          favourites={favourites}
          onClose={() => setPaletteFor(null)}
          onPickType={(code) => {
            const type = fieldTypes.data?.types.find((x) => x.code === code);
            if (!type) return;
            setFieldEdit({ mode: "add", containerId: paletteFor.containerId, question: newQuestion(code, type.defaults) });
            setPaletteFor(null);
          }}
          onPickFavourite={(fav) => {
            setFieldEdit({ mode: "add", containerId: paletteFor.containerId, question: fromFavourite(fav) });
            setPaletteFor(null);
          }}
          onPickPreset={(preset) => {
            const type = fieldTypes.data?.types.find((x) => x.code === "single-choice");
            setFieldEdit({ mode: "add", containerId: paletteFor.containerId, question: fromPreset(preset, type?.defaults ?? {}) });
            setPaletteFor(null);
          }}
        />
      )}

      {fieldEdit?.mode === "add" && (
        <FieldDialog
          key={fieldEdit.question.id}
          mode={fieldEdit.mode}
          question={fieldEdit.question}
          earlier={earlierThan(fieldEdit.containerId, fieldEdit.question, fieldEdit.mode)}
          scoring={content.scoring !== false}
          fieldTypes={fieldTypes.data ?? FALLBACK_TYPES}
          incidentRolesTaken={content.kind === "incident" ? takenRoles(content, fieldEdit.question.id) : undefined}
          extras={extras}
          onClose={() => setFieldEdit(null)}
          onSave={(question) => {
            const { mode, containerId } = fieldEdit;
            draft.edit((c) => (mode === "add" ? addQuestion(c, containerId, question) : replaceQuestion(c, question)));
            setFieldEdit(null);
          }}
          onSaveFavourite={async (name, fieldType, settings) => {
            await favourites.create(name, fieldType, settings);
            toast.show({ message: `Saved "${name}" as a favourite`, tone: "success" });
          }}
        />
      )}

      {editingDetails && (
        <ChecklistDetailsDialog
          checklist={checklist}
          lookups={lookups}
          submitLabel="Save changes"
          onClose={() => setEditingDetails(false)}
          onSave={async (body) => {
            await saveDetails(body);
            setEditingDetails(false);
            toast.show({ message: "Details saved", tone: "success" });
          }}
        />
      )}
    </div>
  );
}

function SectionsList({
  content,
  pageId,
  pageTitle,
  editable,
  reorderable,
  collapsed,
  matches,
  actions,
  onMove,
}: {
  content: Content;
  pageId: string;
  pageTitle: string;
  editable: boolean;
  reorderable: boolean;
  collapsed: Set<string>;
  matches: Set<string> | null;
  actions: SectionActions;
  onMove: (from: number, to: number) => void;
}) {
  const page = content.pages.find((p) => p.id === pageId);
  return (
    <ReorderSections
      label={`Sections on ${pageTitle}`}
      sections={page?.sections ?? []}
      editable={editable && reorderable}
      onMove={onMove}
      render={(s) => (
        <SectionView
          content={content}
          container={s}
          level="section"
          editable={editable}
          reorderable={reorderable}
          collapsed={collapsed}
          matches={matches}
          actions={actions}
        />
      )}
    />
  );
}

function ReorderSections({
  label,
  sections,
  editable,
  onMove,
  render,
}: {
  label: string;
  sections: Section[];
  editable: boolean;
  onMove: (from: number, to: number) => void;
  render: (s: Section) => ReactNode;
}) {
  return (
    <ReorderList
      className="ga-builder__sections"
      label={label}
      items={sections}
      getKey={(s) => s.id}
      getLabel={(s) => s.title?.trim() || "Untitled section"}
      disabled={!editable}
      onMove={onMove}
      renderItem={render}
    />
  );
}
