import { can, useCan, useHost } from "@getaudits/host-contract";
import { AuditStrip, Button, EmptyState, ErrorPanel, PageHeader, SelectField, Spinner, useToast } from "@getaudits/ui-kit";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useFormsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { ACTIONS } from "../features";
import { createChecklist } from "../library/checklistsApi";
import { ChecklistDetailsDialog } from "../library/ChecklistDetailsDialog";
import { TemplateLibraryPage } from "../library/TemplateLibraryPage";
import { listIndustries, type IndustryOut } from "../library/templatesApi";
import { useLookups } from "../shared/useLookups";
import { getGetStarted, putGetStarted, type GetStartedIn, type GetStartedOut, type SendDeps } from "./getStartedApi";
import { LearnList } from "./learn";
import { TrialWelcome } from "./TrialWelcome";
import { BuildForm, TemplateRequestForm } from "./RequestForms";

export type TabId = "template" | "scratch" | "build" | "request" | "learn";

/** The three ways to a first checklist, as choice cards (018 FR-018-12). */
const CHOICES: { value: TabId; label: string; description: string; marks: string }[] = [
  { value: "template", label: "Start from a template", description: "Pick a ready made checklist for your industry and make it your own.", marks: "pppppppp.pppppppp.pppppp" },
  { value: "scratch", label: "Start from scratch", description: "Add your own pages, sections and questions in the builder.", marks: "oooooooo.oooooooo.oooooo" },
  { value: "build", label: "Build it for me", description: "Send us your paper or spreadsheet checklist and we build it.", marks: "pppppppp.oooooooo.oooooo" },
];
/** The two quieter ways, under "Need something else?". */
const LINKS: { value: TabId; label: string }[] = [
  { value: "request", label: "Request a template" },
  { value: "learn", label: "Read the guides" },
];
/** What usually comes next, each in another module and shown only to those who can open it. */
const NEXT = [
  { to: "/configuration/users", label: "Invite your team", action: "user:portal:view" },
  { to: "/schedules/new", label: "Schedule the first audit", action: "schedule:portal:create" },
  { to: "/notifications/rules", label: "Choose who gets the report", action: "distribution:portal:view" },
];
const ALL: TabId[] = ["template", "scratch", "build", "request", "learn"];

type Props = {
  root: string;
  builderPath: (id: string) => string;
  /** For tests: how request files are posted to the store. */
  deps?: SendDeps;
};

/**
 * Get started (FR-008-01 to 08): five ways to get a first checklist and Skip to home. The host
 * sends a user here on first sign in while the tenant still needs it (plan A8); from then on it is
 * reachable from the Checklists menu. The tab is kept in `?tab=` so links and the back button work.
 */
export function GetStartedPage({ root, builderPath, deps }: Props) {
  const canEdit = useCan(ACTIONS.edit);
  const canFull = useCan(ACTIONS.archive);
  const canCreate = useCan(ACTIONS.create);
  const client = useFormsClient();
  const platform = usePlatformClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const tab = (ALL.find((t) => t === params.get("tab")) ?? "template") as TabId;
  const [state, setState] = useState<GetStartedOut | null>(null);
  const [stateError, setStateError] = useState<ApiProblem | null>(null);
  const [industries, setIndustries] = useState<IndustryOut[]>([]);
  const [attempt, setAttempt] = useState(0);
  const [choosing, setChoosing] = useState(false);
  const [skipping, setSkipping] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    setStateError(null);
    getGetStarted(platform, abort.signal).then(setState, (err: unknown) => {
      if (!isAbort(err)) setStateError(problemOf(err));
    });
    listIndustries(client, abort.signal).then(setIndustries, () => undefined);
    return () => abort.abort();
  }, [platform, client, attempt]);

  if (!canEdit) {
    return <EmptyState title="Get started is for checklist editors" description="Ask an administrator for edit access to checklists." />;
  }

  function choose(next: TabId): void {
    setParams({ tab: next }, { replace: true });
  }

  async function skip(): Promise<void> {
    setSkipping(true);
    try {
      // Only full checklist access may finish get started (FR-008-18); others just go home.
      if (canFull && !state?.done) await putGetStarted(platform, { done: true });
    } catch (err) {
      toast.show({ tone: "error", message: `Could not save that you skipped: ${problemOf(err).message}` });
    }
    navigate("/");
  }

  const industry = state?.industry ?? "";
  const requestsPath = `${root}get-started/requests`;
  return (
    <>
      <PageHeader
        title="Set up your first checklist"
        description="Pick a way in. You can change everything later, and come back here from the Checklists menu."
        actions={
          <Button onClick={() => void skip()} disabled={skipping}>
            Skip to home
          </Button>
        }
      />
      <TrialWelcome />
      <div className="ga-forms-choices" role="group" aria-label="Ways to get started">
        {CHOICES.map((c) => (
          <button
            key={c.value}
            type="button"
            className="ga-forms-choice"
            aria-pressed={tab === c.value}
            aria-describedby={`ga-forms-choice-${c.value}`}
            onClick={() => choose(c.value)}
          >
            <AuditStrip marks={c.marks} decorative />
            <span className="ga-forms-choice__title">{c.label}</span>
            <span id={`ga-forms-choice-${c.value}`} className="ga-forms-choice__text">
              {c.description}
            </span>
          </button>
        ))}
      </div>
      <section className="ga-forms-choice-panel" aria-label={[...CHOICES, ...LINKS].find((c) => c.value === tab)?.label}>
        {tab === "template" ? (
          stateError ? (
            <ErrorPanel title="Could not load your settings" message={stateError.message} onRetry={() => setAttempt((a) => a + 1)} />
          ) : !state ? (
            <Spinner label="Loading" />
          ) : canFull && (!industry || choosing) ? (
            <IndustryStep
              industries={industries}
              current={industry}
              onCancel={industry ? () => setChoosing(false) : undefined}
              onSave={async (body) => {
                setState(await putGetStarted(platform, body));
                setChoosing(false);
                // The library follows the new industry, not one left in the URL.
                setParams({ tab: "template" }, { replace: true });
              }}
            />
          ) : (
            <>
              {industry && canFull ? (
                <p>
                  <Button size="sm" onClick={() => setChoosing(true)}>
                    Change industry
                  </Button>
                </p>
              ) : null}
              <TemplateLibraryPage embedded defaultIndustry={industry} builderPath={builderPath} templatePath={(id) => `${root}templates/${id}`} />
            </>
          )
        ) : tab === "scratch" ? (
          <Scratch canCreate={canCreate} builderPath={builderPath} />
        ) : tab === "build" ? (
          <BuildForm requestsPath={requestsPath} deps={deps} />
        ) : tab === "request" ? (
          <TemplateRequestForm key={industry} requestsPath={requestsPath} deps={deps} industries={industries} industry={industry} />
        ) : (
          <LearnList guidePath={(id) => `${root}get-started/learn/${id}`} />
        )}
      </section>
      <div className="ga-forms-more">
        <NextSteps />
        <section aria-labelledby="ga-forms-else">
          <h2 id="ga-forms-else">Need something else?</h2>
          <p>Ask for a template we do not have yet, or read a short guide.</p>
          <div className="ga-actions">
            {LINKS.map((l) => (
              <Link key={l.value} className="ga-button ga-button--secondary" to={`?tab=${l.value}`} replace aria-current={tab === l.value ? "page" : undefined}>
                {l.label}
              </Link>
            ))}
            <Link className="ga-button ga-button--secondary" to={requestsPath}>
              My requests
            </Link>
          </div>
        </section>
      </div>
    </>
  );
}

/** "After that": the steps that follow a first checklist. */
function NextSteps() {
  const { entitlement } = useHost();
  const steps = NEXT.filter((n) => can(entitlement, n.action));
  if (!steps.length) return null;
  return (
    <section aria-labelledby="ga-forms-next">
      <h2 id="ga-forms-next">After that</h2>
      <ol className="ga-forms-next">
        {steps.map((n) => (
          <li key={n.to}>
            <Link to={n.to}>{n.label}</Link>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** "Select your industry": one choice, can be changed later (FR-008-04). */
function IndustryStep({
  industries,
  current,
  onSave,
  onCancel,
}: {
  industries: IndustryOut[];
  current: string;
  onSave: (body: GetStartedIn) => Promise<void>;
  onCancel?: () => void;
}) {
  const [value, setValue] = useState(current);
  const [error, setError] = useState<string | undefined>();
  const [saving, setSaving] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!value) {
      setError("Choose your industry");
      return;
    }
    setSaving(true);
    try {
      await onSave({ industry: value as GetStartedIn["industry"] });
    } catch (err) {
      setError(problemOf(err).message);
      setSaving(false);
    }
  }
  return (
    <form onSubmit={submit} noValidate aria-label="Select your industry">
      <h2>Select your industry</h2>
      <p>We show the templates for your industry first. You can change it later.</p>
      <SelectField
        label="Industry"
        required
        value={value}
        placeholder="Choose an industry"
        error={error}
        options={industries.map((i) => ({ value: i.id, label: i.label }))}
        onChange={(e) => setValue(e.target.value)}
      />
      <Button variant="primary" type="submit" disabled={saving}>
        Show templates
      </Button>
      {onCancel ? <Button onClick={onCancel}>Cancel</Button> : null}
    </form>
  );
}

/** Start from scratch: two sentences and the create checklist dialog (FR-008-05). */
function Scratch({ canCreate, builderPath }: { canCreate: boolean; builderPath: (id: string) => string }) {
  const client = useFormsClient();
  const navigate = useNavigate();
  const lookups = useLookups();
  const [creating, setCreating] = useState(false);
  return (
    <section aria-label="Start from scratch">
      <p>
        The checklist builder lets you add pages, sections and questions, with scores, photos and comments where you need them.
        Name your checklist, build it, then publish it when it is ready for auditors.
      </p>
      {canCreate ? (
        <Button variant="primary" onClick={() => setCreating(true)}>
          Take me to the checklist builder
        </Button>
      ) : null}
      {creating ? (
        <ChecklistDetailsDialog
          lookups={lookups}
          submitLabel="Create and open"
          onClose={() => setCreating(false)}
          onSave={async (body) => {
            const made = await createChecklist(client, body);
            navigate(builderPath(made.id));
          }}
        />
      ) : null}
    </section>
  );
}
