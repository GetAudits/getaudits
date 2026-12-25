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
  Spinner,
  useToast,
  type Column,
  type TableQuery,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useActionsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { SETTINGS } from "../features";
import { PAGE_SIZES } from "../list/actionsApi";
import { allActiveRules, listRules, ruleLog, ruleMoves, type RuleQuery, type SettingPicks } from "../settings/settingsApi";
import { useSettingPicks } from "../settings/useSettingPicks";
import { ChangeLog } from "../shared/ChangeLog";
import { Tabs } from "@getaudits/ui-kit";
import { usePagedList } from "../shared/usePagedList";
import { RuleDialog } from "./RuleDialog";
import { RULE_TYPE_LABEL, type RuleOut, type RuleType } from "./rulesModel";

type Tab = "all" | RuleType | "assignees" | "archived" | "log";

const TABS: { key: Tab; label: string }[] = [
  { key: "all", label: "All rules" },
  ...(Object.keys(RULE_TYPE_LABEL) as RuleType[]).map((t) => ({ key: t as Tab, label: RULE_TYPE_LABEL[t] })),
  { key: "assignees", label: "All assignees" },
  { key: "archived", label: "Archived" },
  { key: "log", label: "Change log" },
];

const INITIAL: RuleQuery = { status: "active", ruleType: "all", search: "", page: 1, size: 25 };

type Move = { rule: RuleOut; verb: "archive" | "restore" | "makeDefault" };

const MOVE_TEXT = {
  archive: { title: "Archive", done: "archived", message: "It stops choosing assignees for new actions." },
  restore: { title: "Restore", done: "restored", message: "It chooses assignees for new actions again." },
  makeDefault: { title: "Make default", done: "is now the default", message: "It applies when no other rule matches." },
} as const;

function names(ids: string[], known: Map<string, string>, none: string): string {
  if (ids.length === 0) return none;
  const shown = ids.slice(0, 3).map((id) => known.get(id) ?? "No longer available");
  return ids.length > 3 ? `${shown.join(", ")} and ${ids.length - 3} more` : shown.join(", ");
}

type AssigneeRow = { key: string; name: string; email: string | null; outside: boolean; rules: string[] };

/** Every assignee across the active rules, with the rules that name them (FR-006-24). */
export function assigneeRows(rules: RuleOut[]): AssigneeRow[] {
  const rows = new Map<string, AssigneeRow>();
  for (const r of rules) {
    for (const a of r.assignees) {
      const key = a.userId ?? `email:${a.email}`;
      const row = rows.get(key) ?? { key, name: a.name, email: a.email ?? null, outside: !a.userId, rules: [] };
      row.rules.push(r.name);
      rows.set(key, row);
    }
  }
  return [...rows.values()].sort((a, b) => a.name.localeCompare(b.name));
}

function AllAssignees({ search }: { search: string }) {
  const client = useActionsClient();
  const [rules, setRules] = useState<RuleOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [page, setPage] = useState({ page: 1, size: 25 });
  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    allActiveRules(client, controller.signal).then(setRules, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [client, attempt]);
  if (error) return <ErrorPanel title="Could not load the assignees" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />;
  if (!rules) return <Spinner label="Loading assignees" />;
  const text = search.trim().toLowerCase();
  const rows = assigneeRows(rules).filter((r) => !text || `${r.name} ${r.email ?? ""}`.toLowerCase().includes(text));
  const columns: Column<AssigneeRow>[] = [
    { key: "name", header: "Assignee", render: (r) => r.name },
    { key: "email", header: "Email", render: (r) => r.email ?? "None" },
    { key: "kind", header: "Kind", render: (r) => (r.outside ? "Outside GetAudits" : "Person in GetAudits") },
    { key: "rules", header: "Rules", render: (r) => r.rules.join(", ") },
  ];
  return (
    <DataTable
      caption="All assignees"
      columns={columns}
      rows={rows.slice((page.page - 1) * page.size, page.page * page.size)}
      getRowId={(r) => r.key}
      page={page.page}
      size={page.size}
      total={rows.length}
      sizeOptions={PAGE_SIZES}
      onChange={(t: TableQuery) => setPage({ page: t.page, size: t.size })}
      emptyState={<EmptyState title={text ? "No assignees match the search" : "No rules name anyone yet"} />}
    />
  );
}

/** Assignee rules: tabs by type, All assignees, Archived and a change log (FR-006-24). */
export function AssigneeRulesPage() {
  const client = useActionsClient();
  const toast = useToast();
  const canCreate = useCan(SETTINGS.create);
  const canEdit = useCan(SETTINGS.edit);
  const canArchive = useCan(SETTINGS.archive);
  const { picks, error: picksError, retry } = useSettingPicks();
  const [tab, setTab] = useState<Tab>("all");
  const [assigneeSearch, setAssigneeSearch] = useState("");
  const load = useCallback((q: RuleQuery, signal: AbortSignal) => listRules(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(INITIAL, load);
  const [editing, setEditing] = useState<{ rule: RuleOut | null } | null>(null);
  const [move, setMove] = useState<Move | null>(null);
  const [busy, setBusy] = useState(false);
  const log = useMemo(() => ruleLog(client), [client]);
  const locationNames = useMemo(() => new Map((picks?.locations ?? []).map((l) => [l.id, l.name])), [picks]);
  const checklistNames = useMemo(() => new Map((picks?.checklists ?? []).map((c) => [c.id, c.name])), [picks]);

  function changeTab(next: Tab) {
    setTab(next);
    if (next === "archived") filter({ status: "archived", ruleType: "all" });
    else if (next !== "assignees" && next !== "log") filter({ status: "active", ruleType: next });
  }

  async function confirm() {
    if (!move) return;
    setBusy(true);
    try {
      await ruleMoves(client, move.rule.id)[move.verb]();
      toast.show({ tone: "success", message: `${move.rule.name} ${MOVE_TEXT[move.verb].done}` });
      setMove(null);
      reload();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  const columns: Column<RuleOut>[] = [
    {
      key: "name",
      header: "Name",
      render: (r) => (
        <>
          {r.name}
          {r.isDefault ? <span className="ga-sub">Default rule</span> : null}
        </>
      ),
    },
    { key: "type", header: "Type", render: (r) => RULE_TYPE_LABEL[r.ruleType] },
    { key: "locations", header: "Locations", render: (r) => names(r.locationIds, locationNames, "Any") },
    {
      key: "checklists",
      header: "Checklists",
      render: (r) => (picks?.checklists === null && r.checklistIds.length ? `${r.checklistIds.length} checklists` : names(r.checklistIds, checklistNames, "Any")),
    },
    { key: "assignees", header: "Assignees", render: (r) => r.assignees.map((a) => a.name).join(", ") },
    { key: "status", header: "Status", render: (r) => <RecordStatus archived={r.status === "archived"} /> },
  ];

  const ready = (p: SettingPicks | null): p is SettingPicks => p !== null;

  return (
    <>
      <PageHeader
        title="Assignee rules"
        description="Who gets an action when a question fails."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" disabled={!ready(picks)} onClick={() => setEditing({ rule: null })}>
              Add rule
            </Button>
          ) : null
        }
      />
      {picksError ? <ErrorPanel title="Could not load the lists to choose from" message={picksError.message} code={picksError.code} onRetry={retry} /> : null}
      <Tabs label="Assignee rules" idPrefix="rules" tabs={TABS} value={tab} onChange={changeTab} />
      <div id="rules-panel" role="tabpanel" aria-labelledby={`rules-tab-${tab}`}>
        {tab === "log" ? (
          <ChangeLog caption="Change log of assignee rules" load={log} />
        ) : tab === "assignees" ? (
          <>
            <SearchBox label="Search assignees" placeholder="Name or email" onSearch={setAssigneeSearch} />
            <AllAssignees search={assigneeSearch} />
          </>
        ) : (
          <>
            {error ? (
              <ErrorPanel title="Could not load assignee rules" message={error.message} code={error.code} onRetry={reload} />
            ) : (
              <DataTable
                caption={tab === "archived" ? "Archived assignee rules" : "Assignee rules"}
                columns={columns}
                rows={data?.items ?? []}
                getRowId={(r) => r.id}
                page={query.page}
                size={query.size}
                total={data?.total ?? 0}
                sizeOptions={PAGE_SIZES}
                onChange={(t: TableQuery) => setPage(t.page, t.size)}
                loading={loading}
                emptyState={<EmptyState title={query.search ? "No rules match the search" : "No rules here"} />}
                filters={
                  <FilterBar
                    resultCount={data?.total}
                    resultLabel={(n) => `${n} ${n === 1 ? "rule" : "rules"}`}
                    search={<SearchBox label="Search rules" placeholder="Rule name" onSearch={(search) => filter({ search })} />}
                   />
                }
                rowActions={(r) =>
                  r.status === "archived" ? (
                    canArchive ? (
                      <Button size="sm" variant="secondary" aria-label={`Restore ${r.name}`} onClick={() => setMove({ rule: r, verb: "restore" })}>
                        Restore
                      </Button>
                    ) : null
                  ) : (
                    <>
                      {canEdit && ready(picks) ? (
                        <Button size="sm" variant="secondary" aria-label={`Change ${r.name}`} onClick={() => setEditing({ rule: r })}>
                          Change
                        </Button>
                      ) : null}
                      {canEdit && !r.isDefault ? (
                        <Button size="sm" variant="secondary" aria-label={`Make ${r.name} the default`} onClick={() => setMove({ rule: r, verb: "makeDefault" })}>
                          Make default
                        </Button>
                      ) : null}
                      {canArchive && !r.isDefault ? (
                        <Button size="sm" variant="secondary" aria-label={`Archive ${r.name}`} onClick={() => setMove({ rule: r, verb: "archive" })}>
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
      {editing && ready(picks) ? (
        <RuleDialog
          rule={editing.rule}
          picks={picks}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      {move ? (
        <ConfirmDialog
          open
          title={`${MOVE_TEXT[move.verb].title} ${move.rule.name}?`}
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
