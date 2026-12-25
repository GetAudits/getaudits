import { useCan, useHost } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  ConfirmDialog,
  DataTable,
  DateTimeText,
  Dialog,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterSelect,
  PageHeader,
  Pagination,
  SearchBox,
  SelectField,
  useToast,
  useListView,
  ViewSwitch,
  type Column,
} from "@getaudits/ui-kit";
import { lazy, Suspense, useCallback, useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router";
import { useFormsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import { Tabs } from "../shared/Choice";
import { RowMenu, type MenuItem } from "../shared/RowMenu";
import { AddHere, useMore } from "@getaudits/ui-parts/add-here";
import { useLookups, type Lookups } from "../shared/useLookups";
import { usePagedList } from "../shared/usePagedList";
import { ChecklistDetailsDialog } from "./ChecklistDetailsDialog";
import {
  bulkAction,
  createChecklist,
  DEFAULT_QUERY,
  duplicateChecklist,
  listChecklists,
  setArchived,
  STATUS_LABEL,
  type BulkIn,
  type BulkOut,
  type ChecklistOut,
  type ChecklistQuery,
} from "./checklistsApi";
import { countsText, LOCAL_ZONE } from "./format";
import { PreviewDialog } from "./PreviewDialog";

// Create with AI and Convert document load only when opened (010 T11).
const AiStart = lazy(() => import("../ai/AiStart"));

type BulkKind = BulkIn["action"];

const BULK_LABEL: Record<BulkKind, string> = {
  archive: "Archive",
  publish: "Publish latest draft",
  unpublish: "Unpublish",
  assign_department: "Assign to department",
};
const BULK_VERB: Record<BulkKind, string> = {
  archive: "archive",
  publish: "publish",
  unpublish: "unpublish",
  assign_department: "assign department",
};

function StatusBadge({ c }: { c: ChecklistOut }) {
  const live = c.status !== "draft";
  return (
    <>
      <span className={live ? "ga-forms-badge ga-forms-badge--published" : "ga-forms-badge"}>{STATUS_LABEL[c.status]}</span>
      {c.aiDrafted ? (
        <>
          {" "}
          <AiDraftBadge />
        </>
      ) : null}
    </>
  );
}

/** Created from AI output and not yet edited or published (FR-010-07). */
export function AiDraftBadge() {
  return <span className="ga-forms-badge ga-forms-badge--ai">AI draft</span>;
}

function versionText(c: ChecklistOut): string {
  if (!c.publishedVersion) return "Not published";
  return c.inUse ? `Version ${c.publishedVersion}` : `Version ${c.publishedVersion}, not in use`;
}

type Props = {
  /** Where the builder for a checklist lives, for example `/forms/builder/<id>`. */
  builderPath: (id: string) => string;
  /** The page that shows where a checklist is used (028). */
  usesPath: (id: string) => string;
};

/**
 * Checklist builder library (FR-003-01 to 07): My forms and Archived forms as cards or a list,
 * filters and sort, bulk actions, and a menu per checklist.
 */
export function LibraryPage({ builderPath, usesPath }: Props) {
  const client = useFormsClient();
  const host = useHost();
  const { session, entitlement } = host;
  const toast = useToast();
  const navigate = useNavigate();
  const lookups = useLookups();
  const [allDepartments, moreDepartment] = useMore(lookups.departments);
  const canCreate = useCan(ACTIONS.create);
  const canEdit = useCan(ACTIONS.edit);
  const canArchive = useCan(ACTIONS.archive);
  const load = useCallback(
    (q: ChecklistQuery, signal: AbortSignal) => listChecklists(client, q, session.userId, signal),
    [client, session.userId],
  );
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_QUERY, load);
  const [view, setView] = useListView("Checklist library", "grid");
  const [filterKey, setFilterKey] = useState(0);
  const [creating, setCreating] = useState(false);
  const [aiStart, setAiStart] = useState<"create" | "convert" | null>(null);
  // AI features show only while an administrator has them on (FR-010-02, 05, 08).
  const aiOn = entitlement.flags.ai === true;
  const [previewing, setPreviewing] = useState<ChecklistOut | null>(null);
  const [archiving, setArchiving] = useState<ChecklistOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulkKind, setBulkKind] = useState<BulkKind | "">("");
  const [bulkDepartment, setBulkDepartment] = useState("");
  const [confirmBulk, setConfirmBulk] = useState(false);
  const [bulkReport, setBulkReport] = useState<{ kind: BulkKind; out: BulkOut; names: Map<string, string> } | null>(null);

  const rows = useMemo(() => data?.items ?? [], [data]);
  const bulkKinds = useMemo(() => {
    const kinds: BulkKind[] = [];
    if (canEdit) kinds.push("publish", "assign_department");
    if (canArchive) kinds.push("unpublish", "archive");
    return kinds;
  }, [canEdit, canArchive]);
  const bulkAllowed = bulkKinds.length > 0 && !query.archived;

  function query_(patch: Partial<Omit<ChecklistQuery, "page" | "size">>): void {
    setSelected(new Set());
    filter(patch);
  }

  async function act(run: () => Promise<unknown>, message: string): Promise<void> {
    try {
      await run();
      toast.show({ message, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
  }

  function menuItems(c: ChecklistOut): MenuItem[] {
    const items: MenuItem[] = [];
    if (c.archived) {
      items.push({ label: "Preview", onSelect: () => setPreviewing(c) });
      if (canArchive) {
        items.push({ label: "Restore", onSelect: () => void act(() => setArchived(client, c.id, false), "Checklist restored") });
      }
      return items;
    }
    items.push({ label: canEdit ? "Edit" : "Open", onSelect: () => navigate(builderPath(c.id)) });
    items.push({ label: "Preview", onSelect: () => setPreviewing(c) });
    items.push({ label: "Where it is used", onSelect: () => navigate(usesPath(c.id)) });
    if (canCreate) {
      items.push({ label: "Duplicate", onSelect: () => void act(() => duplicateChecklist(client, c.id), "Checklist duplicated") });
    }
    if (canArchive) items.push({ label: "Archive", tone: "danger", onSelect: () => setArchiving(c) });
    return items;
  }

  function toggle(id: string, on: boolean): void {
    setSelected((s) => {
      const next = new Set(s);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  async function runBulk(): Promise<void> {
    if (!bulkKind) return;
    const ids = rows.map((r) => r.id).filter((id) => selected.has(id));
    const names = new Map(rows.map((r) => [r.id, r.name]));
    const body: BulkIn =
      bulkKind === "assign_department" ? { action: bulkKind, ids, departmentId: bulkDepartment } : { action: bulkKind, ids };
    setBusy(true);
    try {
      const out = await bulkAction(client, body);
      setBulkReport({ kind: bulkKind, out, names });
      setSelected(new Set());
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
      setConfirmBulk(false);
    }
  }

  function applyBulk(): void {
    if (bulkKind === "archive" || bulkKind === "unpublish") setConfirmBulk(true);
    else void runBulk();
  }

  const select = (c: ChecklistOut) =>
    bulkAllowed ? (
      <Checkbox label={`Select ${c.name}`} checked={selected.has(c.id)} onChange={(e) => toggle(c.id, e.target.checked)} />
    ) : null;

  const columns: Column<ChecklistOut>[] = [
    ...(bulkAllowed ? [{ key: "select", header: "Select", render: (c: ChecklistOut) => select(c) }] : []),
    { key: "name", header: "Name", render: (c) => c.name },
    { key: "status", header: "Status", render: (c) => <StatusBadge c={c} /> },
    { key: "version", header: "Version", render: versionText },
    { key: "counts", header: "Questions", render: countsText },
    { key: "departments", header: "Departments", render: (c) => c.departmentIds.map(lookups.departmentLabel).join(", ") },
    { key: "owner", header: "Owner", render: (c) => c.ownerName },
    { key: "updated", header: "Last updated", render: (c) => <DateTimeText value={c.updatedAt} timeZone={LOCAL_ZONE} /> },
  ];

  const activeFilters = [query.search, query.status, query.department, query.tag, query.mine].filter(Boolean).length;
  const empty = activeFilters ? (
    <EmptyState title="No checklists match" description="Change or clear the filters." />
  ) : query.archived ? (
    <EmptyState title="No archived checklists" description="Archived checklists appear here and can be restored." />
  ) : (
    <EmptyState title="No checklists yet" description={canCreate ? "Start from scratch to build the first one." : undefined} />
  );

  const filters = (
    <FilterBar
      activeCount={activeFilters}
      onClear={() => {
        setFilterKey((k) => k + 1);
        setSelected(new Set());
        reset();
        filter({ archived: query.archived });
      }}
      search={
        <SearchBox key={`search-${filterKey}`} label="Search checklists" onSearch={(search) => query_({ search })} />
      }
    >
      <FilterSelect
        label="Status"
        value={query.status}
        placeholder="Any status"
        options={[
          { value: "draft", label: "Draft" },
          { value: "published", label: "Published" },
          { value: "changes", label: "Published with changes" },
        ]}
        onChange={(e) => query_({ status: e.target.value as ChecklistQuery["status"] })}
      />
      <FilterSelect
        label="Department"
        value={query.department}
        placeholder="Any department"
        options={lookups.departments.map((d) => ({ value: d.id, label: d.label }))}
        onChange={(e) => query_({ department: e.target.value })}
      />
      <FilterSelect
        label="Tag"
        value={query.tag}
        placeholder="Any tag"
        options={lookups.tags.map((t) => ({ value: t.id, label: t.label }))}
        onChange={(e) => query_({ tag: e.target.value })}
      />
      <Checkbox label="Created by me" checked={query.mine} onChange={(e) => query_({ mine: e.target.checked })} />
      <SelectField
        label="Sort by"
        value={query.sort}
        options={[
          { value: "updated", label: "Recently updated" },
          { value: "name", label: "Name" },
          { value: "used", label: "Most used" },
        ]}
        onChange={(e) => query_({ sort: e.target.value as ChecklistQuery["sort"] })}
      />
    </FilterBar>
  );

  const allOnPage = rows.length > 0 && rows.every((r) => selected.has(r.id));
  const bulkBar = bulkAllowed ? (
    <div className="ga-forms-toolbar" aria-label="Bulk actions" role="group">
      <Checkbox
        label="Select all on this page"
        checked={allOnPage}
        onChange={(e) => setSelected(e.target.checked ? new Set(rows.map((r) => r.id)) : new Set())}
      />
      {/* What to do shows once something is chosen (029). */}
      {selected.size > 0 ? (
        <>
      <SelectField
        label="Bulk action"
        value={bulkKind}
        placeholder="Choose an action"
        options={bulkKinds.map((k) => ({ value: k, label: BULK_LABEL[k] }))}
        onChange={(e) => setBulkKind(e.target.value as BulkKind | "")}
      />
      {bulkKind === "assign_department" ? (
        <>
        <SelectField
          label="Department to assign"
          value={bulkDepartment}
          placeholder="Choose a department"
          options={allDepartments.map((d) => ({ value: d.id, label: d.label }))}
          onChange={(e) => setBulkDepartment(e.target.value)}
        />
        <AddHere
            host={host}
            kind="department"
            onAdded={(item) => {
              moreDepartment({ id: item.id, label: item.name });
              setBulkDepartment(item.id);
              lookups.reload();
            }}
          />
          </>
      ) : null}
      <Button
        disabled={busy || selected.size === 0 || !bulkKind || (bulkKind === "assign_department" && !bulkDepartment)}
        onClick={applyBulk}
      >
        {`Apply to ${selected.size} selected`}
      </Button>
        </>
      ) : null}
    </div>
  ) : null;

  const cards = (
    <>
      <ul className="ga-forms-cards">
        {rows.map((c) => (
          <li key={c.id}>
            <ChecklistCard c={c} lookups={lookups} select={select(c)} menu={<RowMenu label={`Actions for ${c.name}`} items={menuItems(c)} />} />
          </li>
        ))}
      </ul>
      {rows.length === 0 ? empty : null}
      <Pagination
        page={query.page}
        size={query.size}
        total={data?.total ?? 0}
        sizeOptions={[12, 24, 48]}
        label="Checklist pages"
        disabled={loading}
        onChange={setPage}
      />
    </>
  );

  return (
    <>
      <PageHeader
        title="Checklist builder"
        description="Build, publish and manage the checklists auditors use."
        actions={
          canCreate ? (
            <div className="ga-forms-start">
              <Button variant="primary" onClick={() => setCreating(true)}>
                Start from scratch
              </Button>
              {aiOn ? (
                <>
                  <Button variant="secondary" onClick={() => setAiStart("create")}>
                    Create with AI
                  </Button>
                  <Button variant="secondary" onClick={() => setAiStart("convert")}>
                    Convert document
                  </Button>
                </>
              ) : null}
            </div>
          ) : undefined
        }
      />
      <Tabs
        label="Checklist lists"
        value={query.archived ? "archived" : "active"}
        options={[
          { value: "active", label: "My checklists" },
          { value: "archived", label: "Archived checklists" },
        ]}
        onChange={(v) => query_({ archived: v === "archived" })}
      >
        <div className="ga-forms-toolbar">
          <div className="ga-forms-toolbar__end">
            <ViewSwitch view={view} onChange={setView} />
          </div>
        </div>
        {error ? (
          <ErrorPanel title="Could not load checklists" message={error.message} code={error.code} onRetry={reload} />
        ) : view === "list" ? (
          <>
            {bulkBar}
            <DataTable
              caption="Checklists"
              views={false}
              columns={columns}
              rows={rows}
              getRowId={(c) => c.id}
              page={query.page}
              size={query.size}
              total={data?.total ?? 0}
              loading={loading}
              onChange={({ page, size }) => setPage(page, size)}
              emptyState={empty}
              filters={filters}
              rowActions={(c) => <RowMenu label={`Actions for ${c.name}`} items={menuItems(c)} />}
            />
          </>
        ) : (
          <>
            {filters}
            {bulkBar}
            <div aria-busy={loading}>{cards}</div>
          </>
        )}
      </Tabs>
      {creating ? (
        <ChecklistDetailsDialog
          lookups={lookups}
          submitLabel="Create and open"
          onClose={() => setCreating(false)}
          onSave={async (body) => {
            const made = await createChecklist(client, body);
            setCreating(false);
            navigate(builderPath(made.id));
          }}
        />
      ) : null}
      {aiStart ? (
        <Suspense fallback={null}>
          <AiStart key={aiStart} mode={aiStart} onClose={() => setAiStart(null)} builderPath={builderPath} />
        </Suspense>
      ) : null}
      {previewing ? <PreviewDialog checklist={previewing} onClose={() => setPreviewing(null)} /> : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive checklist?"
        message={
          archiving
            ? `${archiving.name} can no longer be used for new audits. Its versions are kept, and you can restore it later.`
            : ""
        }
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setArchived(client, archiving.id, true), "Checklist archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
      <ConfirmDialog
        open={confirmBulk}
        title={`${bulkKind === "unpublish" ? "Unpublish" : "Archive"} ${selected.size} ${selected.size === 1 ? "checklist" : "checklists"}?`}
        message={
          bulkKind === "unpublish"
            ? "They can no longer be used for new audits until published again."
            : "They can no longer be used for new audits. Their versions are kept, and you can restore them later."
        }
        confirmLabel={bulkKind === "unpublish" ? "Unpublish" : "Archive"}
        tone="danger"
        busy={busy}
        onCancel={() => setConfirmBulk(false)}
        onConfirm={() => void runBulk()}
      />
      {bulkReport ? <BulkReport report={bulkReport} onClose={() => setBulkReport(null)} /> : null}
    </>
  );
}

function ChecklistCard({
  c,
  lookups,
  select,
  menu,
}: {
  c: ChecklistOut;
  lookups: Lookups;
  select: ReactNode;
  menu: ReactNode;
}) {
  return (
    <article className="ga-forms-card" aria-label={c.name}>
      <div className="ga-forms-card__head">
        {select}
        <h2 className="ga-forms-card__title">{c.name}</h2>
        {menu}
      </div>
      <p className="ga-forms-card__meta">
        <StatusBadge c={c} /> {versionText(c)}
      </p>
      <p className="ga-forms-card__meta">{countsText(c)}</p>
      {c.departmentIds.length > 0 ? (
        <ul className="ga-forms-chips" aria-label="Departments">
          {c.departmentIds.map((id) => (
            <li key={id} className="ga-tag">
              {lookups.departmentLabel(id)}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="ga-forms-card__meta">
        Owner: {c.ownerName}. Updated <DateTimeText value={c.updatedAt} timeZone={LOCAL_ZONE} />
      </p>
    </article>
  );
}

function BulkReport({
  report,
  onClose,
}: {
  report: { kind: BulkKind; out: BulkOut; names: Map<string, string> };
  onClose: () => void;
}) {
  const failed = report.out.results.filter((r) => !r.ok);
  const done = report.out.results.length - failed.length;
  return (
    <Dialog open title={`Bulk ${BULK_VERB[report.kind]} results`} onClose={onClose} size="md" footer={<Button onClick={onClose}>Close</Button>}>
      <p>{`${done} done, ${failed.length} not done`}</p>
      {failed.length > 0 ? (
        <ul>
          {failed.map((r) => (
            <li key={r.id}>{`${report.names.get(r.id) ?? r.id}: ${r.message ?? r.code ?? "Not done"}`}</li>
          ))}
        </ul>
      ) : null}
    </Dialog>
  );
}
