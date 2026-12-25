import { Button, DateTimeText, ErrorPanel, SettingsSection, Spinner, Status } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { readApiError } from "../api/client";
import { useSession } from "../session/SessionProvider";
import "./account.css";
import { useApi, post } from "./accountApi";

/** Where I am signed in (031 T2; FR-031-02): end a lost phone's session, or all the others. */

type MySession = {
  id: string;
  device: string;
  country: string | null;
  lastSeenAt: string;
  current: boolean;
};
const PATH = "/api/platform/me/sessions";
const ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;

export function MySessions() {
  const api = useApi();
  const { signOut } = useSession();
  const [rows, setRows] = useState<MySession[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const call = useCallback(
    async (send: () => Promise<Response>): Promise<Response | null> => {
      setError(null);
      try {
        const res = await send();
        if (res.ok) return res;
        // Someone ended this session from another device.
        if (res.status === 401) await signOut();
        else setError((await readApiError(res)).message || "Try again.");
      } catch {
        setError("Could not reach GetAudits. Check your connection and try again.");
      }
      return null;
    },
    [signOut],
  );
  const load = useCallback(async () => {
    const res = await call(() => api.fetch(PATH));
    if (res) setRows((await res.json()) as MySession[]);
  }, [api, call]);
  useEffect(() => {
    void load();
  }, [load]);

  async function end(path: string, message: string) {
    setBusy(path);
    setSaid("");
    if (await call(() => post(api, `${PATH}/${path}`))) {
      setSaid(message);
      await load();
    }
    setBusy(null);
  }

  const others = rows?.filter((s) => !s.current).length ?? 0;
  return (
    <SettingsSection
      title="Where you are signed in"
      help="End a session on a device you have lost. It can take up to 5 minutes to stop working everywhere."
    >
      {error ? <ErrorPanel title="That did not work" message={error} onRetry={() => void load()} /> : null}
      {rows === null ? (
        error ? null : <Spinner label="Loading your sessions" />
      ) : (
        <ul className="ga-sessions">
          {rows.map((s) => (
            <li key={s.id}>
              <span>
                <strong>{s.device}</strong>
                <span className="ga-sub">
                  Last used <DateTimeText value={s.lastSeenAt} timeZone={ZONE} />
                  {s.country ? `, ${s.country}` : ""}
                </span>
              </span>
              {s.current ? (
                <Status tone="run">This device</Status>
              ) : (
                <Button
                  size="sm"
                  aria-label={`End session on ${s.device}`}
                  loading={busy === `${s.id}/end`}
                  disabled={busy !== null}
                  onClick={() => void end(`${s.id}/end`, `${s.device} is signed out.`)}
                >
                  End session
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {said ? <p role="status">{said}</p> : null}
      {others > 1 ? (
        <Button
          loading={busy === "end-others"}
          disabled={busy !== null}
          onClick={() => void end("end-others", "Every other device is signed out.")}
        >
          End all other sessions
        </Button>
      ) : null}
    </SettingsSection>
  );
}
