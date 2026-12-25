import { useHost } from "@getaudits/host-contract";
import { AddHere } from "@getaudits/ui-parts/add-here";
import { useGrowingPicks } from "../shared/useGrowingPicks";
import { Button, Checkbox, ErrorPanel, FormErrors, PageHeader, SelectField, SettingsSection, Spinner, TagField, TextField, useToast, type FormError } from "@getaudits/ui-kit";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useWorkflowsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  createWorkflowApiWorkflowsWorkflowsPost,
  editWorkflowApiWorkflowsWorkflowsWorkflowIdPut,
  getWorkflowApiWorkflowsWorkflowsWorkflowIdGet,
} from "../api/generated/workflows/sdk.gen";
import type { WorkflowOut } from "../api/generated/workflows/types.gen";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { asOptions, usePicks, type Picks } from "../shared/picks";
import { bodyOf, draftOf, emptyLevel, MAX_DUE_HOURS, MAX_LEVELS, newDraft, problemsOf, type Kind, type LevelDraft, type Problems, type WorkflowDraft } from "./model";

/** Loaded when the map is opened: the form does not need it. */
const WorkflowMap = lazy(() => import("./WorkflowMap"));

export type WorkflowEditorProps = { root: string; workflowId?: string; kind?: Kind };

function LevelFields({ n, level, picks, problems, onChange, onRemove, onMove, count }: {
  n: number;
  level: LevelDraft;
  picks: Picks;
  problems: Problems;
  onChange: (next: LevelDraft) => void;
  onRemove: () => void;
  onMove: (by: -1 | 1) => void;
  count: number;
}) {
  return (
    <fieldset className="ga-fieldset ga-workflows-level" aria-describedby={problems[`level-${n}`] ? `level-${n}-error` : undefined}>
      <legend>Level {n}</legend>
      <PickList
        legend={`Level ${n} approvers: people`}
        options={picks.users.map((u) => ({ id: u.id, label: u.name, hint: u.email ?? undefined }))}
        value={level.userIds}
        onChange={(userIds) => onChange({ ...level, userIds })}
        emptyText="No active people."
      />
      <PickList legend={`Level ${n} approvers: roles`} options={asOptions(picks.roles)} value={level.roleIds} onChange={(roleIds) => onChange({ ...level, roleIds })} emptyText="No active roles." />
      <Checkbox
        label="The submitter's manager"
        hint="From the people hierarchy. Skipped when the submitter has no manager."
        checked={level.submitterManager}
        onChange={(e) => onChange({ ...level, submitterManager: e.target.checked })}
      />
      {problems[`level-${n}`] ? (
        <p id={`level-${n}-error`} className="ga-field__error" role="alert">
          {problems[`level-${n}`]}
        </p>
      ) : null}
      <SelectField
        id={`level-${n}-mode`}
        label="Who must approve"
        options={[
          { value: "one", label: "Any one approver" },
          { value: "all", label: "Every approver" },
        ]}
        value={level.mode}
        onChange={(e) => onChange({ ...level, mode: e.target.value === "all" ? "all" : "one" })}
      />
      <TextField
        id={`level-${n}-due`}
        label="Due within (hours)"
        hint={`Whole hours, 1 to ${MAX_DUE_HOURS}. Past this the approval shows as overdue.`}
        inputMode="numeric"
        required
        value={level.dueHours}
        error={problems[`due-${n}`]}
        onChange={(e) => onChange({ ...level, dueHours: e.target.value })}
      />
      <Checkbox label="Approvers must sign" checked={level.requireSignature} onChange={(e) => onChange({ ...level, requireSignature: e.target.checked })} />
      <div className="ga-workflows-level__buttons">
        <Button size="sm" variant="ghost" disabled={n === 1} onClick={() => onMove(-1)}>
          Move level {n} up
        </Button>
        <Button size="sm" variant="ghost" disabled={n === count} onClick={() => onMove(1)}>
          Move level {n} down
        </Button>
        <Button size="sm" variant="ghost" disabled={count === 1} onClick={onRemove}>
          Remove level {n}
        </Button>
      </div>
    </fieldset>
  );
}

const SERVER_FIELD: Record<string, string> = { kind_fixed: "levels" };

function Editor({ root, existing, kind, picks: loaded }: { root: string; existing: WorkflowOut | null; kind: Kind; picks: Picks }) {
  const client = useWorkflowsClient();
  const toast = useToast();
  const navigate = useNavigate();
  const host = useHost();
  const { picks, more } = useGrowingPicks(loaded);
  const [d, setD] = useState<WorkflowDraft>(() => (existing ? draftOf(existing) : newDraft(kind)));
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [view, setView] = useState<"form" | "map">("form");
  // The box open on the map: "start", "level-N", "approved" or "rejected".
  const [step, setStep] = useState("level-1");
  // What takes the focus after a step opens on the map: a field by its id, or the step's own box.
  const focusNext = useRef<string | null>(null);
  useEffect(() => {
    const id = focusNext.current;
    focusNext.current = null;
    if (id) (document.getElementById(id) ?? document.querySelector<HTMLElement>('.ga-workflows-map [aria-pressed="true"]'))?.focus();
  }, [step, d.levels]);
  const openStep = (id: string) => {
    if (view === "map") focusNext.current = id;
    setStep(id);
  };

  function setLevel(i: number, next: LevelDraft) {
    setD({ ...d, levels: d.levels.map((l, j) => (j === i ? next : l)) });
  }
  function moveLevel(i: number, by: -1 | 1) {
    const levels = [...d.levels];
    const [item] = levels.splice(i, 1);
    levels.splice(i + by, 0, item!);
    setD({ ...d, levels });
  }

  async function save() {
    const found = problemsOf(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) {
      // On the map only one box is open, so the first one with a problem opens.
      const n = d.levels.findIndex((_, i) => found[`level-${i + 1}`] || found[`due-${i + 1}`]);
      if (found.scoreBelow) setStep("start");
      else if (n >= 0) setStep(`level-${n + 1}`);
      return;
    }
    setSaving(true);
    try {
      const body = bodyOf(d, existing?.version);
      if (existing) await unwrap(editWorkflowApiWorkflowsWorkflowsWorkflowIdPut({ client, path: { workflow_id: existing.id }, body }));
      else await unwrap(createWorkflowApiWorkflowsWorkflowsPost({ client, body }));
      toast.show({ tone: "success", message: `${body.name} ${existing ? "saved" : "added"}` });
      navigate(root);
    } catch (err) {
      const p = problemOf(err);
      const field = SERVER_FIELD[p.code];
      if (field) setProblems({ [field]: p.message });
      else if (p.code === "version_conflict") setTopError("Someone saved this workflow after you opened it. Go back and open it again to see their changes.");
      else setTopError(p.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    topError ? { message: topError } : null,
    problems.name ? { message: problems.name, field: "workflow-name" } : null,
    problems.scoreBelow ? { message: problems.scoreBelow, field: "workflow-score" } : null,
    problems.levels ? { message: problems.levels } : null,
    ...d.levels.flatMap((_, i) => [
      problems[`level-${i + 1}`] ? { message: problems[`level-${i + 1}`]! } : null,
      problems[`due-${i + 1}`] ? { message: problems[`due-${i + 1}`]!, field: `level-${i + 1}-due` } : null,
    ]),
  ].filter((e): e is FormError => e !== null);

  const audit = d.kind === "audit";
  const appliesTo = (
        <SettingsSection title="Applies to" help="Choose nothing in a list to apply to all of them.">
        <PickList
          legend="Companies"
          options={asOptions(picks.companies)}
          value={d.companyIds}
          onChange={(companyIds) => setD({ ...d, companyIds, locationIds: locationsWithin(d.locationIds, companyIds, picks) })}
          emptyText="No companies in your access."
        />
        <PickList
          legend="Locations"
          options={picks.locations.filter((l) => !d.companyIds.length || d.companyIds.includes(l.companyId)).map((l) => ({ id: l.id, label: l.name, hint: `${l.code}, ${l.companyName}` }))}
          value={d.locationIds}
          onChange={(locationIds) => setD({ ...d, locationIds })}
          emptyText="No locations in your access."
          add={
            <AddHere
              host={host}
              kind="location"
              props={d.companyIds.length === 1 ? { companyId: d.companyIds[0] } : undefined}
              onAdded={(item) => {
                more.location(item);
                const company = item.detail?.companyId;
                setD((x) => ({
                  ...x,
                  // A location outside the chosen companies would be left out, so its company joins them.
                  companyIds: company && x.companyIds.length && !x.companyIds.includes(company) ? [...x.companyIds, company] : x.companyIds,
                  locationIds: [...x.locationIds, item.id],
                }));
              }}
            />
          }
        />
        {picks.checklists ? (
          <PickList legend="Checklists" options={asOptions(picks.checklists)} value={d.checklistIds} onChange={(checklistIds) => setD({ ...d, checklistIds })} emptyText="No published checklists."
            add={
              <AddHere
                host={host}
                kind="checklist"
                onAdded={(item) => {
                  more.checklist(item);
                  setD((x) => ({ ...x, checklistIds: [...x.checklistIds, item.id] }));
                }}
              />
            }
          />
        ) : (
          <p className="ga-picklist__hint">You cannot read checklists, so this workflow keeps the checklists it has ({d.checklistIds.length || "all"}).</p>
        )}
        <PickList legend="Departments" options={asOptions(picks.departments)} value={d.departmentIds} onChange={(departmentIds) => setD({ ...d, departmentIds })} emptyText="No departments."
          add={
            <AddHere
              host={host}
              kind="department"
              onAdded={(item) => {
                more.department(item);
                setD((x) => ({ ...x, departmentIds: [...x.departmentIds, item.id] }));
              }}
            />
          }
        />
        <PickList legend="Submitted by people in roles" options={asOptions(picks.roles)} value={d.submitterRoleIds} onChange={(submitterRoleIds) => setD({ ...d, submitterRoleIds })} emptyText="No roles." />

        </SettingsSection>
  );
  const conditions = (
        <SettingsSection title="Conditions" help="Every condition you set must hold. With none set, every submission in scope needs approval.">
        {audit ? (
          <>
            <TextField
              id="workflow-score"
              label="Score below (%)"
              hint="Leave empty for any score."
              inputMode="decimal"
              value={d.scoreBelow}
              error={problems.scoreBelow}
              onChange={(e) => setD({ ...d, scoreBelow: e.target.value })}
            />
            <Checkbox label="Any failed answer" checked={d.anyFailed} onChange={(e) => setD({ ...d, anyFailed: e.target.checked })} />
          </>
        ) : (
          <>
            <TagField id="workflow-priorities" label="Priority is one of" hint="Type a priority as your actions name it, then press Enter." value={d.priorities} maxTags={50} onChange={(priorities) => setD({ ...d, priorities })} />
            <TagField id="workflow-types" label="Action type is one of" hint="Type an action type, then press Enter." value={d.actionTypes} maxTags={50} onChange={(actionTypes) => setD({ ...d, actionTypes })} />
          </>
        )}

        </SettingsSection>
  );
  const levelFields = (i: number) => (
    <LevelFields
      key={i}
      n={i + 1}
      count={d.levels.length}
      level={d.levels[i]!}
      picks={picks}
      problems={problems}
      onChange={(next) => setLevel(i, next)}
      onRemove={() => {
        setD({ ...d, levels: d.levels.filter((_, j) => j !== i) });
        openStep(`level-${Math.max(1, i)}`);
      }}
      onMove={(by) => {
        moveLevel(i, by);
        openStep(`level-${i + 1 + by}`);
      }}
    />
  );
  const levelsProblem = problems.levels ? (
    <p className="ga-field__error" role="alert">
      {problems.levels}
    </p>
  ) : null;
  const addLevel = (
    <Button
      disabled={d.levels.length >= MAX_LEVELS}
      onClick={() => {
        setD({ ...d, levels: [...d.levels, emptyLevel()] });
        setStep(`level-${d.levels.length + 1}`);
      }}
    >
      Add level
    </Button>
  );

  return (
    <section className="ga-workflows ga-workflows-editor">
      <PageHeader
        title={existing ? `Change ${existing.name}` : audit ? "Add audit workflow" : "Add action workflow"}
        description={
          existing
            ? "Changes apply to submissions from now on. Approvals already running keep the chain they started with."
            : audit
              ? "Holds a submitted audit until its approvers sign it off."
              : "Holds an action submitted for review until its approvers sign it off."
        }
        actions={<Link data-back to={root}>Back to workflows</Link>}
      />
      <div className="ga-switch ga-workflows-view" role="group" aria-label="Show as">
        {(["form", "map"] as const).map((v) => (
          <button key={v} type="button" aria-pressed={v === view} onClick={() => setView(v)}>
            {v === "form" ? "Form" : "Map"}
          </button>
        ))}
      </div>
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        {/* On the map a field is there only while its step is open, so its step opens first. */}
        <div
          onClickCapture={(e) => {
            const field = (e.target as HTMLElement).closest("a")?.getAttribute("href")?.slice(1);
            if (view !== "map" || !field || document.getElementById(field)) return;
            e.preventDefault();
            focusNext.current = field;
            setStep(field === "workflow-score" ? "start" : field.replace(/-due$/, ""));
          }}
        >
          <FormErrors errors={errors} />
        </div>
        <SettingsSection title="Workflow">
        <TextField id="workflow-name" label="Name" required value={d.name} error={problems.name} onChange={(e) => setD({ ...d, name: e.target.value })} />

        </SettingsSection>

        {view === "form" ? (
          <>
            {appliesTo}
            {conditions}
            <SettingsSection title="Approval levels" help="Levels run in order. Nobody approves their own submission.">
              {d.levels.map((_, i) => levelFields(i))}
              {levelsProblem}
              {addLevel}
            </SettingsSection>
          </>
        ) : (
          <Suspense fallback={<Spinner label="Loading the map" />}>
            <WorkflowMap
              draft={d}
              picks={picks}
              problems={problems}
              selected={step}
              onSelect={setStep}
              add={addLevel}
              problem={levelsProblem}
              details={
                step === "start" ? (
                  <>
                    {appliesTo}
                    {conditions}
                  </>
                ) : step.startsWith("level-") ? (
                  levelFields(Number(step.slice(6)) - 1)
                ) : null
              }
            />
          </Suspense>
        )}
        <div className="ga-save-bar">
          <Button type="submit" variant="primary" loading={saving}>
            Save workflow
          </Button>
          <Link className="ga-button ga-button--ghost" to={root}>Cancel</Link>
        </div>
      </form>
    </section>
  );
}

/** Chosen locations that still belong to the chosen companies: a location of a company no
 * longer chosen would make a scope no record matches (CodeAnt on #406). Locations not offered
 * (archived, out of access) are kept, as the pick list shows them for removal. */
export function locationsWithin(locationIds: string[], companyIds: string[], picks: Picks): string[] {
  if (!companyIds.length) return locationIds;
  const companyOf = new Map(picks.locations.map((l) => [l.id, l.companyId]));
  return locationIds.filter((id) => {
    const company = companyOf.get(id);
    return company === undefined || companyIds.includes(company);
  });
}

/** Add or change a workflow (FR-009-02). The kind of a saved workflow cannot change. */
export function WorkflowEditor({ root, workflowId, kind = "audit" }: WorkflowEditorProps) {
  const client = useWorkflowsClient();
  const { picks, error: picksError, retry } = usePicks(true);
  const [existing, setExisting] = useState<WorkflowOut | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!workflowId) return;
    const controller = new AbortController();
    setError(null);
    unwrap(getWorkflowApiWorkflowsWorkflowsWorkflowIdGet({ client, signal: controller.signal, path: { workflow_id: workflowId } })).then(setExisting, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [client, workflowId, attempt]);

  const failure = error ?? picksError;
  if (failure) {
    return (
      <ErrorPanel
        title={error ? "Could not open this workflow" : "Could not load the lists to choose from"}
        message={failure.message}
        code={failure.code}
        onRetry={() => {
          setAttempt((n) => n + 1);
          retry();
        }}
      />
    );
  }
  if (!picks || (workflowId && !existing)) return <Spinner label="Loading" />;
  if (existing?.status === "archived") {
    return <ErrorPanel title="This workflow is archived" message="Restore it from the archived workflows before changing it." />;
  }
  return <Editor root={root} existing={existing} kind={existing?.kind ?? kind} picks={picks} />;
}
