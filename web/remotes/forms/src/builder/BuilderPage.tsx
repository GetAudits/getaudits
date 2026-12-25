import { useCan } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  ConfirmDialog,
  Dialog,
  EmptyState,
  ErrorPanel,
  FilterBar,
  SearchBox,
  SelectField,
  Spinner,
  Tabs,
  TextField,
  NARROW_QUERY,
  tabPanelProps,
  useMediaQuery,
  useToast,
} from "@getaudits/ui-kit";
import { ReorderList, type ItemMoves } from "@getaudits/ui-parts/reorder";
import { type FormEvent, lazy, type ReactNode, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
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
  takenRoles,
  updateContainer,
  updatePage,
  type Content,
  type MoveResult,
  type Question,
  type QuestionFilter,
  type Section,
} from "./model";
import { logicMap } from "./logicMapModel";
import { useFavourites, useFieldTypes, type FieldTypes } from "./fields/api";
import { fromFavourite, fromPreset, newQuestion } from "./fields/edit";
import { FieldDialog, QuestionPanel, type PanelFocus, type QuestionExtras } from "./fields/FieldDialog";
import { pictureApi } from "./fields/pictures";
import { useChecklistPicks } from "./useChecklistPicks";
import { Palette } from "./fields/Palette";
import { BulkBar } from "./BulkBar";
import { Lifecycle } from "./Lifecycle";
import { Outline } from "./Outline";
import { ChecklistSettings } from "./ChecklistSettings";
import { useSectionInView } from "./useSectionInView";
import { RowMenu, type MenuItem } from "../shared/RowMenu";
import { SectionView, type SectionActions } from "./SectionView";
import { AUTOSAVE_DELAY_MS, useDraft, type SaveStatus } from "./useDraft";

type Props = {
  /** Where "Back" goes, for example "/forms/". */
  libraryPath: string;
  /** The page that shows where a checklist is used (028). */
  usesPath: (id: string) => string;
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

/** Loaded when the Logic tab opens. */
const LogicMap = lazy(() => import("./LogicMap"));

type Tab = "questions" | "logic" | "settings";
const TABS: { key: Tab; label: string }[] = [
  { key: "questions", label: "Questions" },
  { key: "logic", label: "Logic" },
  { key: "settings", label: "Settings" },
];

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

function PageTitle({ title, editable, onSave, menu }: { title: string; editable: boolean; onSave: (title: string) => void; menu: MenuItem[] }) {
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
        <RowMenu
          label="Actions for this page"
          items={[
            {
              label: "Rename page",
              onSelect: () => {
                setValue(title);
                setEditing(true);
              },
            },
            ...menu,
          ]}
        />
      )}
    </div>
  );
}

/** The template builder for one checklist's draft (003 T13 to T15). */
export function BuilderPage({ libraryPath, usesPath, autosaveDelay = AUTOSAVE_DELAY_MS }: Props) {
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
  const [tab, setTab] = useState<Tab>("questions");
  const narrow = useMediaQuery(NARROW_QUERY);
  // The outline open as a sheet on a phone (018 FR-018-14); focus returns to its button on close.
  const [pane, setPane] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [panelFocus, setPanelFocus] = useState<PanelFocus>("close");
  const outlineButton = useRef<HTMLButtonElement>(null);
  const closePane = () => {
    setPane(false);
    outlineButton.current?.focus();
  };
  // An opened sheet takes focus, on its close button (CodeAnt review, PR #573).
  useEffect(() => {
    if (pane) document.querySelector<HTMLElement>(".ga-builder__outline.is-open .ga-side-panel__close")?.focus();
  }, [pane]);
  const [sectionTarget, setSectionTarget] = useState<string | null>(null);
  // Once its page is drawn, the section asked for comes into view and takes focus.
  useEffect(() => {
    if (!sectionTarget) return;
    const el = document.getElementById(`section-${sectionTarget}`);
    el?.scrollIntoView?.({ block: "start" });
    el?.focus({ preventScroll: true });
    setSectionTarget(null);
  }, [sectionTarget]);
  const [focusTarget, setFocusTarget] = useState<string | null>(null);

  // After a dialog closes (and returns focus to its opener), move focus to the question shown.
  useEffect(() => {
    if (!focusTarget) return;
    document.getElementById(`question-${focusTarget}`)?.focus();
    setFocusTarget(null);
  }, [focusTarget]);

  const page = content ? (content.pages.find((p) => p.id === pageId) ?? content.pages[0]) : undefined;
  const matches = useMemo(() => (content ? filterQuestions(content, filter) : null), [content, filter]);
  const all = useMemo(() => (content ? allQuestions(content) : []), [content]);
  const numbers = useMemo(() => new Map(all.map((q, i) => [q.id, i + 1])), [all]);
  const inView = useSectionInView(`${checklist?.id} ${tab} ${page?.id} ${(page?.sections ?? []).map((x) => x.id).join(" ")}`);

  const goTo = (id: string, section?: string) => {
    setPageId(id);
    if (!section) return;
    setCollapsed((set) => new Set([...set].filter((x) => x !== section)));
    setSectionTarget(section);
  };
  const openQuestion = useCallback(
    (id: string, focus: PanelFocus = "close") => {
      const found = content ? findQuestion(content, id) : null;
      if (!content || !found) return;
      const home = content.pages.find((p) => (p.sections ?? []).some((x) => x.id === found.containerId || (x.subsections ?? []).some((y) => y.id === found.containerId)));
      if (home) setPageId(home.id);
      // Its section opens, so the row is there to come back to when the panel closes.
      const boxes = new Set([found.containerId, containerOf(content, found.containerId)?.parent?.id]);
      setCollapsed((set) => new Set([...set].filter((x) => !boxes.has(x))));
      setPanelFocus(focus);
      setFieldEdit({ mode: "edit", containerId: found.containerId, question: found.question });
    },
    [content],
  );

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
      openId: fieldEdit?.mode === "edit" ? fieldEdit.question.id : null,
      numberOf: (id) => numbers.get(id) ?? 0,
      startSelecting: (id) => {
        setFieldEdit(null);
        setSelecting(true);
        setSelected(new Set([id]));
      },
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
        edit: (id) => openQuestion(id),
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
    [draft, applyMove, content, selecting, selected, lookups.tagLabel, openQuestion, numbers, fieldEdit],
  );

  if (loadError) {
    return <EmptyState title="Checklist not available" description={loadError} action={<Link data-back to={libraryPath}>Back to the checklist builder</Link>} />;
  }
  if (draft.state.phase === "failed") {
    return <ErrorPanel title="The draft could not be loaded" message={draft.state.message} onRetry={draft.reload} />;
  }
  if (!checklist || !content || !page) return <Spinner label="Loading checklist" />;

  const status = checklist.status === "published" && draft.saved > 0 ? "changes" : checklist.status;
  const total = all.length;
  const pageAt = content.pages.indexOf(page);
  const nextPage = content.pages[pageAt + 1];
  const sectionsInOrder = content.pages.flatMap((p) => p.sections ?? []);
  const viewedAt = sectionsInOrder.findIndex((x) => x.id === inView);
  const viewed = viewedAt < 0 ? null : { section: sectionsInOrder[viewedAt]!, at: viewedAt + 1, of: sectionsInOrder.length };
  const viewedTitle = viewed?.section.title?.trim() || page.title?.trim() || "Untitled page";
  const tagOptions = lookups.tags.map((t) => ({ value: t.id, label: t.label }));
  const filtering = matches !== null;
  const dependents = removal && content ? dependentsOf(content, [removal.id]) : [];

  /** A question's settings close with its tab, so they never come back with an old copy of it. */
  const changeTab = (next: Tab) => {
    setFieldEdit(null);
    setTab(next);
  };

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
    changeTab("questions");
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
  const existing = new Set(all.map((q) => q.id));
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
            usesPath={usesPath(checklist.id)}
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

      {/* The tabs, and beside them the search, the filters and the View menu (FR-029-05). */}
      <div className="ga-builder__tools">
        <Tabs label="Checklist" idPrefix="builder" tabs={TABS} value={tab} onChange={changeTab} />
      {tab === "questions" && (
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
        moreCount={[filter.type, filter.tag, filter.mandatory, filter.failed].filter(Boolean).length}
        more={
          <>
            <SelectField
              label="Field type"
              value={filter.type ?? ""}
              options={[{ value: "", label: "Any type" }, ...Object.entries(TYPE_NAMES).map(([value, label]) => ({ value, label }))]}
              onChange={(e) => {
                const typed = e.target.value;
                setFilter((f) => ({ ...f, type: typed || undefined }));
              }}
            />
            {tagOptions.length > 0 && (
              <SelectField
                label="Tag"
                value={filter.tag ?? ""}
                options={[{ value: "", label: "Any tag" }, ...tagOptions]}
                onChange={(e) => {
                  const typed = e.target.value;
                  setFilter((f) => ({ ...f, tag: typed || undefined }));
                }}
              />
            )}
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
      )}
      </div>
      <div {...tabPanelProps("builder", tab)} className="ga-builder__panel">
      {tab === "logic" ? (
        <Suspense fallback={<Spinner label="Loading the logic" />}>
          <LogicMap
            map={logicMap(content)}
            editable={editable}
            onOpen={(id) => {
              setFilter({});
              setTab("questions");
              openQuestion(id);
            }}
          />
        </Suspense>
      ) : tab === "settings" ? (
        <ChecklistSettings content={content} checklist={checklist} lookups={lookups} editable={editable} edit={draft.edit} onEditDetails={() => setEditingDetails(true)} />
      ) : (
      <>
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

      {/* Below 48rem the outline is a sheet, opened from a bar that names the section in view. */}
      <button
        ref={outlineButton}
        type="button"
        className="ga-builder__jump"
        aria-expanded={pane}
        onClick={() => setPane((open) => !open)}
      >
        <span className="ga-visually-hidden">Outline:</span>{" "}
        <span>{viewedTitle}</span>
        {viewed ? (
          <>
            <span className="ga-visually-hidden">, section</span>{" "}
            <span className="ga-builder__count">{`${viewed.at} of ${viewed.of}`}</span>
          </>
        ) : null}
      </button>

      <div className="ga-builder__layout" data-editing={fieldEdit?.mode === "edit" || undefined}>
        <Outline
          open={pane}
          onClose={closePane}
          pages={content.pages}
          selectedId={page.id}
          sectionId={inView}
          onSelect={(id, section) => {
            setPane(false);
            goTo(id, section ?? content.pages.find((p) => p.id === id)?.sections?.[0]?.id);
          }}
          matches={matches}
          editable={editable}
          onAdd={() => {
            const next = addPage(content);
            draft.edit(() => next);
            setPageId(next.pages[next.pages.length - 1]!.id);
          }}
        />

        <section className="ga-builder__main" aria-label="Page editor">
          <PageTitle key={page.id} title={page.title ?? ""} editable={editable} onSave={(title) => draft.edit((c) => updatePage(c, page.id, { title }))}
            menu={[
              ...(!filtering && pageAt > 0 ? [{ label: "Move page up", onSelect: () => applyMove((c) => movePage(c, pageAt, pageAt - 1)) }] : []),
              ...(!filtering && pageAt < content.pages.length - 1 ? [{ label: "Move page down", onSelect: () => applyMove((c) => movePage(c, pageAt, pageAt + 1)) }] : []),
              ...(content.pages.length > 1
                ? [{ label: "Remove page", onSelect: () => setRemoval({ kind: "page", id: page.id, name: page.title?.trim() || "Untitled page" }), tone: "danger" as const }]
                : []),
            ]}
          />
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
          {nextPage && (
            <Button size="sm" variant="ghost" onClick={() => goTo(nextPage.id, nextPage.sections?.[0]?.id)}>
              {`Next page: ${nextPage.title?.trim() || "Untitled page"}`}
            </Button>
          )}
        </section>

        {fieldEdit?.mode === "edit" && (
          <QuestionPanel
            key={fieldEdit.question.id}
            question={fieldEdit.question}
            earlier={earlierThan(fieldEdit.containerId, fieldEdit.question, "edit")}
            scoring={content.scoring !== false}
            fieldTypes={fieldTypes.data ?? FALLBACK_TYPES}
            incidentRolesTaken={content.kind === "incident" ? takenRoles(content, fieldEdit.question.id) : undefined}
            extras={extras}
            place={{ at: numbers.get(fieldEdit.question.id) ?? 1, of: total }}
            focus={panelFocus}
            onStep={(by) => {
              const next = all[(numbers.get(fieldEdit.question.id) ?? 1) - 1 + by];
              if (next) openQuestion(next.id, by > 0 ? "next" : "previous");
            }}
            onClose={() => {
              setFocusTarget(fieldEdit.question.id);
              setFieldEdit(null);
            }}
            onSave={(question) => draft.edit((c) => replaceQuestion(c, question))}
            onSaveFavourite={async (name, fieldType, settings) => {
              await favourites.create(name, fieldType, settings);
              toast.show({ message: `Saved "${name}" as a favourite`, tone: "success" });
            }}
          />
        )}
      </div>

      {narrow && editable && !selecting && page.sections?.[0] && (
        <div className="ga-builder__thumb-bar">
          <Button
            variant="primary"
            onClick={() => {
              const at = (page.sections ?? []).find((x) => x.id === inView) ?? page.sections![0]!;
              setPaletteFor({ containerId: at.id, title: at.title?.trim() || "Untitled section" });
            }}
          >
            Add question
          </Button>
        </div>
      )}
      </>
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
      render={(s, moves) => (
        <SectionView
          content={content}
          container={s}
          level="section"
          editable={editable}
          reorderable={reorderable}
          collapsed={collapsed}
          matches={matches}
          actions={actions}
          moves={moves}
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
  render: (s: Section, moves: ItemMoves) => ReactNode;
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
      quiet
      renderItem={(s, _index, moves) => render(s, moves)}
    />
  );
}
