import { useHost } from "@getaudits/host-contract";
import { AddHere } from "@getaudits/ui-parts/add-here";
import { useGrowingPicks } from "../shared/useGrowingPicks";
import { Button, Checkbox, Dialog, ErrorPanel, FormErrors, SelectField, Status, TextField, useToast, type Column, type FormError } from "@getaudits/ui-kit";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  archiveRuleApiNotificationsDistributionRulesRuleIdArchivePost,
  createRuleApiNotificationsDistributionRulesPost,
  editRuleApiNotificationsDistributionRulesRuleIdPut,
  listRulesApiNotificationsDistributionRulesGet,
  listTemplatesApiNotificationsTemplatesGet,
  restoreRuleApiNotificationsDistributionRulesRuleIdRestorePost,
} from "../api/generated/notifications/sdk.gen";
import type { RuleOut, TemplateOut } from "../api/generated/notifications/types.gen";
import { RULES } from "../features";
import { ArchivableList } from "../shared/ArchivableList";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { asOptions, nameMap, names, usePicks, type Picks } from "../shared/picks";
import { describeRecipients, recipientDraft, recipientProblem, RecipientsField, toRecipients, type RecipientDraft } from "../shared/RecipientsField";

type Draft = { name: string; templateId: string; active: boolean; checklistIds: string[]; locationIds: string[]; recipients: RecipientDraft };
type Problems = Partial<Record<"name" | "template" | "recipients", string>>;

export function ruleProblems(d: Draft): Problems {
  const out: Problems = {};
  if (!d.name.trim()) out.name = "Enter a name.";
  else if (d.name.trim().length > 120) out.name = "Use at most 120 characters.";
  if (!d.templateId) out.template = "Choose an email template.";
  const r = recipientProblem(d.recipients, true);
  if (r) out.recipients = r;
  return out;
}

const SERVER_FIELD: Record<string, keyof Problems> = { no_recipients: "recipients", unknown_template: "template" };

function RuleDialog({ rule, picks: loaded, templates, onClose, onSaved }: { rule: RuleOut | null; picks: Picks; templates: TemplateOut[]; onClose: () => void; onSaved: () => void }) {
  const client = useNotificationsClient();
  const toast = useToast();
  const host = useHost();
  const { picks, more } = useGrowingPicks(loaded);
  const [d, setD] = useState<Draft>({
    name: rule?.name ?? "",
    templateId: rule?.templateId ?? templates.find((t) => t.defaultKey === "completion")?.id ?? "",
    active: rule?.active ?? true,
    checklistIds: [...(rule?.checklistIds ?? [])],
    locationIds: [...(rule?.locationIds ?? [])],
    recipients: recipientDraft(rule?.recipients),
  });
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    const found = ruleProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    const body = { name: d.name.trim(), templateId: d.templateId, active: d.active, checklistIds: d.checklistIds, locationIds: d.locationIds, recipients: toRecipients(d.recipients, true) };
    try {
      if (rule) await unwrap(editRuleApiNotificationsDistributionRulesRuleIdPut({ client, path: { rule_id: rule.id }, body: { ...body, version: rule.version } }));
      else await unwrap(createRuleApiNotificationsDistributionRulesPost({ client, body }));
      toast.show({ tone: "success", message: `${body.name} ${rule ? "saved" : "added"}` });
      onSaved();
    } catch (err) {
      const p = problemOf(err);
      const field = SERVER_FIELD[p.code];
      if (field) setProblems({ [field]: p.message });
      else setTopError(p.code === "version_conflict" ? "Someone saved this rule after you opened it. Close and open it again to see their changes." : p.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    topError ? { message: topError } : null,
    problems.name ? { message: problems.name, field: "rule-name" } : null,
    problems.template ? { message: problems.template, field: "rule-template" } : null,
    problems.recipients ? { message: problems.recipients } : null,
  ].filter((e): e is FormError => e !== null);

  return (
    <Dialog
      open
      size="lg"
      title={rule ? `Change ${rule.name}` : "Add distribution rule"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button loading={saving} onClick={() => void save()}>
            Save
          </Button>
        </>
      }
    >
      <FormErrors errors={errors} />
      <TextField id="rule-name" label="Name" required value={d.name} error={problems.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
      <SelectField
        id="rule-template"
        label="Email template"
        required
        placeholder="Choose a template"
        options={templates.map((t) => ({ value: t.id, label: t.name }))}
        value={d.templateId}
        error={problems.template}
        onChange={(e) => setD({ ...d, templateId: e.target.value })}
      />
      <Checkbox label="Active" hint="Only active rules send reports." checked={d.active} onChange={(e) => setD({ ...d, active: e.target.checked })} />
      {picks.checklists ? (
        <PickList legend="Checklists (none chosen means all)" options={asOptions(picks.checklists)} value={d.checklistIds} onChange={(checklistIds) => setD({ ...d, checklistIds })} emptyText="No published checklists."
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
        <p className="ga-notice__meta">You cannot read checklists, so this rule keeps the checklists it has ({d.checklistIds.length || "all"}).</p>
      )}
      <PickList
        legend="Locations (none chosen means all)"
        options={picks.locations.map((l) => ({ id: l.id, label: l.name, hint: `${l.code}, ${l.companyName}` }))}
        value={d.locationIds}
        onChange={(locationIds) => setD({ ...d, locationIds })}
        emptyText="No locations in your access."
        add={
          <AddHere
            host={host}
            kind="location"
            onAdded={(item) => {
              more.location(item);
              setD((x) => ({ ...x, locationIds: [...x.locationIds, item.id] }));
            }}
          />
        }
      />
      <RecipientsField legend="Send the report to" idPrefix="rule" value={d.recipients} onChange={(recipients) => setD({ ...d, recipients })} picks={picks} allowEmails error={problems.recipients} />
    </Dialog>
  );
}

/** Distribution rules: who gets the report of a submitted audit, by email (FR-006-31). */
export function RulesPage() {
  const client = useNotificationsClient();
  const { picks, error: picksError, retry } = usePicks();
  const [templates, setTemplates] = useState<TemplateOut[] | null>(null);
  const [editing, setEditing] = useState<{ rule: RuleOut | null } | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    unwrap(listTemplatesApiNotificationsTemplatesGet({ client, signal: controller.signal, query: { archived: false } })).then(
      (r) => setTemplates(r.items),
      (err: unknown) => {
        if (!isAbort(err)) setTemplates([]);
      },
    );
    return () => controller.abort();
  }, [client, version]);

  const load = useCallback(
    (archived: boolean, signal: AbortSignal) => unwrap(listRulesApiNotificationsDistributionRulesGet({ client, signal, query: { archived } })).then((r) => r.items),
    [client],
  );
  const checklists = useMemo(() => nameMap(picks?.checklists), [picks]);
  const locations = useMemo(() => nameMap(picks?.locations), [picks]);
  const columns: Column<RuleOut>[] = [
    { key: "name", header: "Name", render: (r) => r.name },
    { key: "template", header: "Email template", render: (r) => r.templateName },
    { key: "checklists", header: "Checklists", render: (r) => (picks?.checklists === null && r.checklistIds.length ? `${r.checklistIds.length} checklists` : names(r.checklistIds, checklists, "All")) },
    { key: "locations", header: "Locations", render: (r) => names(r.locationIds, locations, "All") },
    { key: "recipients", header: "Recipients", render: (r) => describeRecipients(r.recipients, picks) },
    { key: "status", header: "Status", render: (r) => <Status tone={r.active ? "ok" : "wait"}>{r.active ? "Active" : "Paused"}</Status> },
  ];
  const ready = picks !== null && templates !== null;

  return (
    <>
      <ArchivableList
        title="Distribution rules"
        description="Who receives a report when an audit is submitted."
        noun="rules"
        addLabel="Add rule"
        actions={RULES}
        load={load}
        columns={columns}
        archive={(id) => unwrap(archiveRuleApiNotificationsDistributionRulesRuleIdArchivePost({ client, path: { rule_id: id } }))}
        restore={(id) => unwrap(restoreRuleApiNotificationsDistributionRulesRuleIdRestorePost({ client, path: { rule_id: id } }))}
        onAdd={() => setEditing({ rule: null })}
        onEdit={(r) => setEditing({ rule: r })}
        version={version}
        ready={ready}
        archiveMessage="It stops sending reports for newly submitted audits."
        restoreMessage="It sends reports again for newly submitted audits."
        notice={picksError ? <ErrorPanel title="Could not load the lists to choose from" message={picksError.message} code={picksError.code} onRetry={retry} /> : null}
      />
      {editing && picks && templates ? (
        <RuleDialog
          rule={editing.rule}
          picks={picks}
          templates={templates}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setVersion((n) => n + 1);
          }}
        />
      ) : null}
    </>
  );
}
