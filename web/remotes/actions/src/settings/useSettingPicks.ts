import { useEffect, useState } from "react";
import { useFormsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { loadSettingPicks, type SettingPicks } from "./settingsApi";

export type PicksState = { picks: SettingPicks | null; error: ApiProblem | null; retry: () => void };

/** Locations, people, fields, departments and checklists for the settings screens. */
export function useSettingPicks(): PicksState {
  const platform = usePlatformClient();
  const forms = useFormsClient();
  const [picks, setPicks] = useState<SettingPicks | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    loadSettingPicks({ platform, forms }, controller.signal).then(setPicks, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [platform, forms, attempt]);
  return { picks, error, retry: () => setAttempt((n) => n + 1) };
}
