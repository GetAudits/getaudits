import { Checkbox, EmptyState, ErrorPanel, PageHeader, Spinner, useToast } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { myPreferencesApiNotificationsMePreferencesGet, setPreferenceApiNotificationsMePreferencesKeyPut } from "../api/generated/notifications/sdk.gen";
import type { PreferenceOut } from "../api/generated/notifications/types.gen";
import { FEATURE_LABEL } from "../shared/labels";

/** Notifications the administrator lets people turn off for themselves (FR-006-40). */
export function PreferencesPage() {
  const client = useNotificationsClient();
  const toast = useToast();
  const [items, setItems] = useState<PreferenceOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [saving, setSaving] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(myPreferencesApiNotificationsMePreferencesGet({ client, signal: controller.signal })).then(
      (res) => setItems(res.items),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, attempt]);

  async function toggle(item: PreferenceOut, on: boolean) {
    setSaving(item.key);
    try {
      const saved = await unwrap(setPreferenceApiNotificationsMePreferencesKeyPut({ client, path: { key: item.key }, body: { on } }));
      setItems((list) => (list ? list.map((i) => (i.key === item.key ? saved : i)) : list));
      toast.show({ tone: "success", message: `${item.name} turned ${on ? "on" : "off"}` });
    } catch (err) {
      const problem = problemOf(err);
      toast.show({ tone: "error", message: problem.code === "not_user_controlled" ? `${item.name} can no longer be turned off by you.` : problem.message });
      if (problem.code === "not_user_controlled") setAttempt((n) => n + 1);
    } finally {
      setSaving(null);
    }
  }

  return (
    <>
      <PageHeader title="My notification preferences" />
      {error ? (
        <ErrorPanel title="Could not load your preferences" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : !items ? (
        <Spinner label="Loading preferences" />
      ) : items.length === 0 ? (
        <EmptyState title="Nothing to choose" description="Your administrator has not let people turn any notification off." />
      ) : (
        <fieldset className="ga-picklist">
          <legend>Send me these notifications</legend>
          {items.map((item) => (
            <Checkbox
              key={item.key}
              label={`${item.name} (${FEATURE_LABEL[item.feature] ?? item.feature})`}
              hint={item.when}
              checked={item.on}
              disabled={saving === item.key}
              onChange={(e) => void toggle(item, e.target.checked)}
            />
          ))}
        </fieldset>
      )}
    </>
  );
}
