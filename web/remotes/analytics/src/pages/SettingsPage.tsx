import { useCan, useHost } from "@getaudits/host-contract";
import { Button, Checkbox, DateTimeText, EmptyState, ErrorPanel, PageHeader, SettingsSection, Spinner, useToast } from "@getaudits/ui-kit";
import { useEffect, useState, type FormEvent } from "react";
import { analyticsFetch } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { SettingsOut } from "../api/generated/analytics/types.gen";
import { ANALYTICS } from "../features";
import { useResource } from "../shared/useResource";

/** The tenant's analytics settings; only Full licences may change them (FR-007-29). */
export function SettingsPage() {
  const { apiClient } = useHost();
  const toast = useToast();
  const canChange = useCan(ANALYTICS.full);
  const result = useResource((signal) => analyticsFetch<SettingsOut>(apiClient, "/settings", { signal }), "settings");
  const [include, setInclude] = useState(false);
  const [saving, setSaving] = useState(false);
  const saved = result.data;
  useEffect(() => {
    if (saved) setInclude(saved.includeInProgress);
  }, [saved]);

  async function save(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await analyticsFetch<SettingsOut>(apiClient, "/settings", { method: "PUT", body: { includeInProgress: include } });
      toast.show({ tone: "success", message: "Analytics settings saved. They apply the next time a page loads." });
      result.reload();
    } catch (error) {
      toast.show({ tone: "error", message: error instanceof ApiFailure ? error.problem.message : "The settings could not be saved." });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="an-page">
      <PageHeader title="Analytics settings" description="These apply to every insights page for everyone in your organisation." />
      {!canChange ? (
        <EmptyState title="Only Full licences can change analytics settings" description="Ask an administrator to change them." />
      ) : result.status === "error" && !saved ? (
        <ErrorPanel title="The settings could not be loaded" message={result.message} onRetry={result.reload} />
      ) : !saved ? (
        <Spinner label="Loading the settings" />
      ) : (
        <form onSubmit={save} aria-label="Analytics settings">
          <SettingsSection title="What counts" help="Which audits the volume figures include.">
          <Checkbox
            label="Include audits in progress in volume figures"
            hint="Audits in progress, and audits pending approval, count in totals, never in average scores. An approved audit counts as submitted; a rejected one is reopened and counts as in progress."
            checked={include}
            onChange={(e) => setInclude(e.target.checked)}
          />
          </SettingsSection>
          <div className="ga-save-bar">
          <Button type="submit" variant="primary" loading={saving} disabled={include === saved.includeInProgress}>
            Save
          </Button>
          {saved.updatedAt ? (
            <p>
              Last changed <DateTimeText value={saved.updatedAt} timeZone="UTC" />.
            </p>
          ) : null}
          </div>
        </form>
      )}
    </div>
  );
}
