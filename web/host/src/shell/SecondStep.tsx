import { Button, ErrorPanel, SettingsSection, Status, TextField } from "@getaudits/ui-kit";
import { lazy, Suspense, useState, type FormEvent } from "react";
import { readApiError } from "../api/client";
import { useSession } from "../session/SessionProvider";
import "./account.css";
import { post, useApi } from "./accountApi";
import { Centered } from "./Centered";

/*
 * A second step at sign-in (031 T4; FR-031-07, 09, 12): set it up by scanning a picture or typing
 * a key, and turn it off with the password and a code. The key is shown once and kept nowhere.
 */

const PATH = "/api/platform/me/second-step";
const NO_ANSWER = "Could not reach GetAudits. Check your connection and try again.";
// The picture's code is fetched only when somebody sets a second step up.
const QrPicture = lazy(() => import("./QrPicture"));

/** One call at a time, with what went wrong in words. */
function useCall() {
  const api = useApi();
  const { signOut } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function call(path: string, body?: unknown): Promise<Response | null> {
    setBusy(true);
    setError(null);
    try {
      const res = await post(api, `${PATH}/${path}`, body);
      if (res.ok) return res;
      if (res.status === 401) await signOut();
      else setError((await readApiError(res)).message || "Try again.");
    } catch {
      setError(NO_ANSWER);
    } finally {
      setBusy(false);
    }
    return null;
  }
  return { call, error, busy };
}

export function CodeField({ value, onChange, hint }: { value: string; onChange: (v: string) => void; hint?: string }) {
  return (
    <TextField
      label="Code from your app"
      hint={hint}
      inputMode="numeric"
      autoComplete="one-time-code"
      pattern="[0-9]{6}"
      maxLength={6}
      value={value}
      onChange={(e) => onChange(e.target.value.trim())}
      required
    />
  );
}

export function SetUpSecondStep({ onDone }: { onDone: () => Promise<void> | void }) {
  const { call, error, busy } = useCall();
  const [setUp, setSetUp] = useState<{ key: string; uri: string } | null>(null);
  const [code, setCode] = useState("");

  async function begin() {
    const res = await call("begin");
    if (res) setSetUp((await res.json()) as { key: string; uri: string });
  }
  async function confirm(e: FormEvent) {
    e.preventDefault();
    if (await call("confirm", { code })) await onDone();
    else setCode("");
  }

  return (
    <>
      {error ? <ErrorPanel title="That did not work" message={error} /> : null}
      {setUp ? (
        <form onSubmit={confirm} aria-label="Set up your second step">
          <ol className="ga-second-step">
            <li>
              <p>In your authenticator app, add an account and scan this picture.</p>
              <Suspense fallback={<div className="ga-qr" />}>
                <QrPicture text={setUp.uri} />
              </Suspense>
              <p>
                Or type this key: <code>{setUp.key.match(/.{1,4}/g)?.join(" ")}</code>
              </p>
            </li>
            <li>
              <CodeField value={code} onChange={setCode} hint="The 6 digits the app shows now." />
            </li>
          </ol>
          <Button type="submit" variant="primary" loading={busy}>
            Turn on
          </Button>
        </form>
      ) : (
        <Button variant="primary" loading={busy} onClick={() => void begin()}>
          Set up
        </Button>
      )}
    </>
  );
}

function TurnOff({ onDone }: { onDone: () => Promise<void> }) {
  const { call, error, busy } = useCall();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await call("off", { password, code })) await onDone();
    else setCode("");
  }
  if (!open) return <Button onClick={() => setOpen(true)}>Turn off</Button>;
  return (
    <form onSubmit={submit} aria-label="Turn off your second step">
      {error ? <ErrorPanel title="Your second step is still on" message={error} /> : null}
      <TextField
        label="Your password"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        required
      />
      <CodeField value={code} onChange={setCode} />
      <Button type="submit" variant="danger" loading={busy}>
        Turn off
      </Button>
      <Button onClick={() => setOpen(false)}>Keep it on</Button>
    </form>
  );
}

export function SecondStepSection() {
  const { state, reload } = useSession();
  if (state.status !== "ready") return null;
  const { secondStepOn, secondStepRequired } = state.me.user;
  return (
    <SettingsSection
      title="Second step"
      help="A code from an app on your phone, after your password. It keeps others out if they learn your password."
    >
      <p>
        <Status tone={secondStepOn ? "ok" : "quiet"}>{secondStepOn ? "On" : "Off"}</Status>
      </p>
      {!secondStepOn ? (
        <SetUpSecondStep onDone={reload} />
      ) : secondStepRequired ? (
        <p>Your organisation asks you to keep it on. New phone? Ask an administrator to reset it.</p>
      ) : (
        <TurnOff onDone={reload} />
      )}
    </SettingsSection>
  );
}

/** Shown instead of everything else until a required second step is set up (FR-031-09). */
export function SecondStepDuePage() {
  const { reload, signOut } = useSession();
  return (
    <Centered>
      <h1>Set up your second step</h1>
      <p>
        Your organisation asks for a code from an app on your phone each time you sign in. Any
        authenticator app works. It takes about a minute.
      </p>
      <SetUpSecondStep onDone={reload} />
      <Button onClick={() => void signOut()}>Sign out</Button>
    </Centered>
  );
}
