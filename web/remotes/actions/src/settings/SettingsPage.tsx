import { useCan } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorPanel,
  FilterBar,
  PageHeader,
  RecordStatus,
  SearchBox,
  useToast,
  type Column,
  type TableQuery,
} from "@getaudits/ui-kit";
import { useCallback, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useActionsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { SETTINGS } from "../features";
import { PAGE_SIZES } from "../list/actionsApi";
import { ChangeLog } from "../shared/ChangeLog";
import { Tabs } from "@getaudits/ui-kit";
import { usePagedList } from "../shared/usePagedList";
import { configurationLog, configurationMoves, listConfigurations, type ListQuery } from "./settingsApi";
import { APPLY_LABEL, SCOPE_LABEL, type ConfigurationOut } from "./settingsModel";

type Tab = "active" | "archived" | "log";

const TABS: { key: Tab; label: string }[] = [
  { key: "active", label: "Active" },
  { key: "archived", label: "Archived" },
  { key: "log", label: "Change log" },
];

const INITIAL: ListQuery = { status: "active", search: "", page: 1, size: 25 };

type Move = { config: ConfigurationOut; verb: "archive" | "restore" | "makeDefault" };

const MOVE_TEXT = {
  archive: { title: "Archive", done: "archived", message: "New actions stop using it; actions already raised keep their version." },
  restore: { title: "Restore", done: "restored", message: "It can be matched to new actions again." },
  makeDefault: { title: "Make default", done: "is now the default", message: "Actions no other configuration covers will use it." },
} as const;

/** Action settings: the configurations, with Active, Archived and a change log (FR-006-23). */
export function SettingsPage({ root }: { root: string }) {
  const client = useActionsClient();
  const toast = useToast();
  const navigate = useNavigate();
  const canCreate = useCan(SETTINGS.create);
  const canEdit = useCan(SETTINGS.edit);
  const canArchive = useCan(SETTINGS.archive);
  const [tab, setTab] = useState<Tab>("active");
  const load = useCallback((q: ListQuery, signal: AbortSignal) => listConfigurations(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(INITIAL, load);
  const [move, setMove] = useState<Move | null>(null);
  const [busy, setBusy] = useState(false);
  const log = useMemo(() => configurationLog(client), [client]);

  function changeTab(next: Tab) {
    setTab(next);
    if (next !== "log") filter({ status: next });
  }

  async function confirm() {
    if (!move) return;
    setBusy(true);
    try {
      await configurationMoves(client, move.config.id)[move.verb]();
      toast.show({ tone: "success", message: `${move.config.name} ${MOVE_TEXT[move.verb].done}` });
      setMove(null);
      reload();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  const columns: Column<ConfigurationOut>[] = [
    {
      key: "name",
      header: "Name",
      render: (c) => (
        <>
          <Link to={`${root}settings/${c.id}`}>{c.name}</Link>
          {c.isDefault ? <span className="ga-sub">Default</span> : null}
        </>
      ),
    },
    { key: "actionType", header: "Action type", render: (c) => c.actionType },
    { key: "source", header: "Source", render: (c) => APPLY_LABEL[c.applyMode as keyof typeof APPLY_LABEL] ?? c.applyMode },
    { key: "customFields", header: "Custom fields", align: "end", render: (c) => c.customFieldCount },
    {
      key: "scope",
      header: "Scope",
      render: (c) =>
        c.scope === "all"
          ? SCOPE_LABEL.all
          : `${SCOPE_LABEL[c.scope]}: ${c.scope === "checklists" ? c.scopeChecklistIds.length : c.scopeDepartmentIds.length}`,
    },
    { key: "priorities", header: "Priority levels", align: "end", render: (c) => c.priorityLevels },
    { key: "status", header: "Status", render: (c) => <RecordStatus archived={c.status !== "active"} /> },
  ];

  return (
    <>
      <PageHeader
        title="Action settings"
        description="What people fill in, and what it takes to close an action."
        actions={canCreate ? <Button variant="primary" className="ga-button--add" onClick={() => navigate(`${root}settings/new`)}>Add configuration</Button> : null}
      />
      <Tabs variant="segmented" label="Action settings" idPrefix="settings" tabs={TABS} value={tab} onChange={changeTab} />
      <div id="settings-panel" role="tabpanel" aria-labelledby={`settings-tab-${tab}`}>
        {tab === "log" ? (
          <ChangeLog caption="Change log of action settings" load={log} />
        ) : (
          <>
            {error ? (
              <ErrorPanel title="Could not load action settings" message={error.message} code={error.code} onRetry={reload} />
            ) : (
              <DataTable
                views={false}
                caption={tab === "active" ? "Action configurations" : "Archived action configurations"}
                columns={columns}
                rows={data?.items ?? []}
                getRowId={(c) => c.id}
                page={query.page}
                size={query.size}
                total={data?.total ?? 0}
                sizeOptions={PAGE_SIZES}
                onChange={(t: TableQuery) => setPage(t.page, t.size)}
                loading={loading}
                emptyState={<EmptyState title={query.search ? "No configurations match the search" : "No configurations here"} />}
                filters={
                  <FilterBar
                    resultCount={data?.total}
                    resultLabel={(n) => `${n} ${n === 1 ? "configuration" : "configurations"}`}
                    search={<SearchBox label="Search configurations" placeholder="Name or action type" onSearch={(search) => filter({ search })} />}
                   />
                }
                rowActions={(c) =>
                  c.status === "archived" ? (
                    canArchive ? (
                      <Button size="sm" variant="secondary" aria-label={`Restore ${c.name}`} onClick={() => setMove({ config: c, verb: "restore" })}>
                        Restore
                      </Button>
                    ) : null
                  ) : (
                    <>
                      {canEdit && !c.isDefault ? (
                        <Button size="sm" variant="secondary" aria-label={`Make ${c.name} the default`} onClick={() => setMove({ config: c, verb: "makeDefault" })}>
                          Make default
                        </Button>
                      ) : null}
                      {canArchive && !c.isDefault ? (
                        <Button size="sm" variant="secondary" aria-label={`Archive ${c.name}`} onClick={() => setMove({ config: c, verb: "archive" })}>
                          Archive
                        </Button>
                      ) : null}
                    </>
                  )
                }
              />
            )}
          </>
        )}
      </div>
      {move ? (
        <ConfirmDialog
          open
          title={`${MOVE_TEXT[move.verb].title} ${move.config.name}?`}
          message={MOVE_TEXT[move.verb].message}
          confirmLabel={MOVE_TEXT[move.verb].title}
          tone={move.verb === "archive" ? "danger" : "primary"}
          busy={busy}
          onConfirm={() => void confirm()}
          onCancel={() => setMove(null)}
        />
      ) : null}
    </>
  );
}
