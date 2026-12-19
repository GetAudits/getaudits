import { useCan } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  ConfirmDialog,
  EmptyState,
  ErrorPanel,
  PageHeader,
  Spinner,
  TreeView,
  useToast,
  type TreeNode,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useMemo, useState, type KeyboardEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import { people, type PersonNode } from "../users/usersApi";
import { listNodes, listTypes, setNodeArchived, trail, type HierarchyTypeOut, type NodeOut } from "./hierarchyApi";
import { MoveNodeDialog, NodeFormDialog } from "./NodeDialogs";
import { TypesDialog } from "./TypesDialog";

type Tab = "locations" | "people";
type Editing = { node?: NodeOut; parent?: NodeOut } | null;

function locationsLabel(n: NodeOut): string {
  return `${n.hierarchyTypeName}, ${n.locationCount} ${n.locationCount === 1 ? "location" : "locations"}`;
}

/** Nodes in a tree by parent; a node whose parent is missing becomes a top-level node. */
export function buildTree<T>(items: T[], id: (t: T) => string, parent: (t: T) => string | null, toNode: (t: T) => TreeNode): TreeNode[] {
  const ids = new Set(items.map(id));
  const children = new Map<string, T[]>();
  const roots: T[] = [];
  for (const item of items) {
    const p = parent(item);
    if (p && ids.has(p) && p !== id(item)) children.set(p, [...(children.get(p) ?? []), item]);
    else roots.push(item);
  }
  const placed = new Set<string>();
  const make = (item: T): TreeNode => {
    placed.add(id(item));
    const kids = (children.get(id(item)) ?? []).filter((k) => !placed.has(id(k)));
    return { ...toNode(item), children: kids.map(make) };
  };
  const tree = roots.map(make);
  // A reports-to loop has no top; show each unplaced member at the top level so no one is hidden.
  for (const item of items) if (!placed.has(id(item))) tree.push(make(item));
  return tree;
}

/**
 * Location hierarchy: the node tree with create, edit, move, archive and restore, hierarchy
 * types with one analytics spine, and the People tab (FR-002-44, AC-002-26, plan A14, Q7).
 */
export function HierarchyPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.hierarchy.create);
  const canEdit = useCan(ACTIONS.hierarchy.edit);
  const canArchive = useCan(ACTIONS.hierarchy.archive);
  const canSeePeople = useCan(ACTIONS.user.view);
  const [tab, setTab] = useState<Tab>("locations");
  const [nodes, setNodes] = useState<NodeOut[] | null>(null);
  const [archived, setArchived] = useState<NodeOut[]>([]);
  const [types, setTypes] = useState<HierarchyTypeOut[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editing, setEditing] = useState<Editing>(null);
  const [moving, setMoving] = useState<NodeOut | null>(null);
  const [archiving, setArchiving] = useState<NodeOut | null>(null);
  const [typesOpen, setTypesOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    Promise.all([
      listNodes(client, false, abort.signal),
      listTypes(client, abort.signal),
      showArchived ? listNodes(client, true, abort.signal) : Promise.resolve([]),
    ])
      .then(([active, kinds, old]) => {
        setNodes(active);
        setTypes(kinds);
        setArchived(old);
      })
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(problemOf(err).message);
      });
    return () => abort.abort();
  }, [client, showArchived, version]);

  const byId = useMemo(() => new Map((nodes ?? []).map((n) => [n.id, n])), [nodes]);
  const tree = useMemo(
    () =>
      buildTree(
        nodes ?? [],
        (n) => n.id,
        (n) => n.parentId,
        (n) => ({ id: n.id, label: n.name, meta: locationsLabel(n) }),
      ),
    [nodes],
  );
  const selected = selectedId ? byId.get(selectedId) : undefined;

  async function act(run: () => Promise<unknown>, message: string): Promise<void> {
    try {
      await run();
      toast.show({ message, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
  }

  function onTabKey(e: KeyboardEvent) {
    if (!canSeePeople || (e.key !== "ArrowRight" && e.key !== "ArrowLeft")) return;
    const next: Tab = tab === "locations" ? "people" : "locations";
    setTab(next);
    document.getElementById(`hierarchy-tab-${next}`)?.focus();
  }

  return (
    <>
      <PageHeader
        title="Location hierarchy"
        actions={<Button onClick={() => setTypesOpen(true)}>Hierarchy types</Button>}
      />
      <div className="ga-tabs" role="tablist" aria-label="Hierarchy" onKeyDown={onTabKey}>
        {(canSeePeople ? (["locations", "people"] as Tab[]) : (["locations"] as Tab[])).map((t) => (
          <button
            key={t}
            id={`hierarchy-tab-${t}`}
            type="button"
            role="tab"
            className="ga-tab"
            aria-selected={tab === t}
            aria-controls={`hierarchy-panel-${t}`}
            tabIndex={tab === t ? 0 : -1}
            onClick={() => setTab(t)}
          >
            {t === "locations" ? "Locations" : "People"}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`hierarchy-panel-${tab}`} aria-labelledby={`hierarchy-tab-${tab}`}>
        {tab === "people" ? (
          <PeopleTab />
        ) : error ? (
          <ErrorPanel title="Could not load the hierarchy" message={error} onRetry={reload} />
        ) : nodes === null ? (
          <Spinner label="Loading the hierarchy" />
        ) : (
          <>
            <Checkbox label="Show archived" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
            <div className="ga-split">
              <TreeView label="Location hierarchy" nodes={tree} selectedId={selectedId} onSelect={setSelectedId} />
              {selected ? (
                <section className="ga-card" aria-label={selected.name}>
                  <h2>{selected.name}</h2>
                  <dl className="ga-details">
                    <dt>Code</dt>
                    <dd>{selected.code}</dd>
                    <dt>Type</dt>
                    <dd>{selected.hierarchyTypeName}</dd>
                    <dt>Place</dt>
                    <dd>{trail(selected, byId)}</dd>
                    <dt>Locations</dt>
                    <dd>{selected.locationCount}</dd>
                    <dt>Child nodes</dt>
                    <dd>{selected.childCount}</dd>
                    <dt>Tags</dt>
                    <dd>{selected.tags.length ? selected.tags.join(", ") : "None"}</dd>
                  </dl>
                  <div className="ga-actions">
                    {canCreate ? <Button onClick={() => setEditing({ parent: selected })}>Add child</Button> : null}
                    {canEdit ? <Button onClick={() => setEditing({ node: selected })}>Edit</Button> : null}
                    {canEdit && selected.parentId ? <Button onClick={() => setMoving(selected)}>Move</Button> : null}
                    {canArchive && selected.parentId ? (
                      <Button variant="danger" onClick={() => setArchiving(selected)}>
                        Archive
                      </Button>
                    ) : null}
                  </div>
                </section>
              ) : (
                <EmptyState title="Choose a node" description="Select a node in the tree to see its details." />
              )}
            </div>
            {showArchived ? (
              <section aria-label="Archived nodes">
                <h2>Archived nodes</h2>
                {archived.length === 0 ? (
                  <p className="ga-hint">No archived nodes.</p>
                ) : (
                  <ul className="ga-card__list">
                    {archived.map((n) => (
                      <li key={n.id} className="ga-card__item">
                        <span>
                          {n.name} ({n.hierarchyTypeName}, {n.code})
                        </span>
                        {canArchive ? (
                          <Button
                            size="sm"
                            aria-label={`Restore ${n.name}`}
                            onClick={() => void act(() => setNodeArchived(client, n.id, false), "Node restored")}
                          >
                            Restore
                          </Button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ) : null}
          </>
        )}
      </div>
      {editing ? (
        <NodeFormDialog
          node={editing.node}
          parent={editing.parent}
          types={types}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            toast.show({ message: editing.node ? "Node updated" : "Node created", tone: "success" });
            setEditing(null);
            setSelectedId(saved.id);
            reload();
          }}
        />
      ) : null}
      {moving && nodes ? (
        <MoveNodeDialog
          node={moving}
          nodes={nodes}
          onClose={() => setMoving(null)}
          onMoved={() => {
            toast.show({ message: "Node moved", tone: "success" });
            setMoving(null);
            reload();
          }}
        />
      ) : null}
      {typesOpen ? (
        <TypesDialog
          types={types}
          canCreate={canCreate}
          canEdit={canEdit}
          onClose={() => setTypesOpen(false)}
          onChanged={() => {
            toast.show({ message: "Hierarchy types saved", tone: "success" });
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive node?"
        message={archiving ? `${archiving.name} leaves the tree. You can restore it later.` : ""}
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setNodeArchived(client, archiving.id, true), "Node archived").finally(() => {
            setBusy(false);
            setArchiving(null);
            setSelectedId(null);
          });
        }}
      />
    </>
  );
}

/** The users' reports-to chain as a read-only tree (Q7). */
function PeopleTab() {
  const client = usePlatformClient();
  const [rows, setRows] = useState<PersonNode[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    people(client, abort.signal)
      .then(setRows)
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(problemOf(err).message);
      });
    return () => abort.abort();
  }, [client, version]);
  const tree = useMemo(
    () =>
      buildTree(
        rows ?? [],
        (p) => p.id,
        (p) => p.reportsToUserId,
        (p) => ({ id: p.id, label: p.name }),
      ),
    [rows],
  );
  if (error) return <ErrorPanel title="Could not load people" message={error} onRetry={() => setVersion((v) => v + 1)} />;
  if (rows === null) return <Spinner label="Loading people" />;
  if (rows.length === 0) return <EmptyState title="No people yet" description="Invite people on the Users page." />;
  return <TreeView label="People hierarchy" nodes={tree} />;
}
