import { Button, ErrorPanel, PageHeader, SettingsSection, TextField } from "@getaudits/ui-kit";
import { Fragment, useMemo, useState, type FormEvent } from "react";
import { createApiClient, readApiError } from "../api/client";
import { useSession } from "../session/SessionProvider";
import { Centered } from "./Centered";

/*
 * My account (009 T30; FR-009-36, 37): change my password, and verify my mobile number so I can
 * sign in with a code. Loaded only when opened, or when a password has expired, so it stays out of
 * the host's first load.
 */

function useApi() {
  const { auth, apiBase, fetchImpl } = useSession();
  return useMemo(
    () =>
      createApiClient({
        baseUrl: apiBase,
        getToken: () => auth.getAccessToken(),
        getCompanyId: () => null,
        fetchImpl,
      }),
    [auth, apiBase, fetchImpl],
  );
}

function post(api: ReturnType<typeof useApi>, path: string, body?: unknown) {
  return api.fetch(path, {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export function ChangePasswordForm({ onDone }: { onDone: () => void }) {
  const api = useApi();
  const { state } = useSession();
  const minLength = (state.status === "ready" && state.me.governance?.minPasswordLength) || 10;
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const mismatch = again !== "" && again !== next;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (mismatch) return;
    setBusy(true);
    setError(null);
    try {
      const res = await post(api, "/api/platform/me/password", {
        currentPassword: current,
        newPassword: next,
      });
      if (!res.ok) {
        setError((await readApiError(res)).message || "The password could not be changed");
        return;
      }
      setCurrent("");
      setNext("");
      setAgain("");
      onDone();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Change password">
      {error ? <ErrorPanel title="Password not changed" message={error} /> : null}
      <TextField
        label="Current password"
        type="password"
        autoComplete="current-password"
        value={current}
        onChange={(e) => setCurrent(e.target.value)}
        required
      />
      <TextField
        label="New password"
        type="password"
        autoComplete="new-password"
        hint={`At least ${minLength} characters.`}
        minLength={minLength}
        value={next}
        onChange={(e) => setNext(e.target.value)}
        required
      />
      <TextField
        label="New password again"
        type="password"
        autoComplete="new-password"
        value={again}
        error={mismatch ? "The new passwords do not match." : undefined}
        onChange={(e) => setAgain(e.target.value)}
        required
      />
      <Button type="submit" loading={busy}>
        Change password
      </Button>
    </form>
  );
}

function MobileSection() {
  const api = useApi();
  const { state, reload } = useSession();
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (state.status !== "ready") return null;
  const { phone, mobileVerified } = state.me.user;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const res = await post(api, "/api/platform/me/mobile/code");
      if (res.ok) setSent(true);
      else setError((await readApiError(res)).message || "The code could not be sent");
    } finally {
      setBusy(false);
    }
  }

  async function verify(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await post(api, "/api/platform/me/mobile/verify", { code });
      if (res.ok) {
        setSent(false);
        setCode("");
        await reload();
      } else {
        setError((await readApiError(res)).message || "The code could not be checked");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <SettingsSection title="Mobile number" help="Used for sign-in codes.">
      {!phone ? (
        <p>No mobile number is on your profile. Ask an administrator to add it.</p>
      ) : mobileVerified ? (
        <p role="status">{`${phone} is verified. You can sign in with a code sent to it.`}</p>
      ) : (
        <>
          <p>{`Verify ${phone} to sign in with a code sent to it.`}</p>
          {error ? <ErrorPanel title="Not verified" message={error} /> : null}
          {sent ? (
            <form onSubmit={verify} aria-label="Verify mobile number">
              <TextField
                label="Code"
                hint="The 6 digit code we sent. It expires in 5 minutes."
                autoFocus
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                value={code}
                onChange={(e) => setCode(e.target.value.trim())}
                required
              />
              <Button type="submit" variant="primary" loading={busy}>
                Verify
              </Button>
              <Button onClick={() => void send()} disabled={busy}>
                Send a new code
              </Button>
            </form>
          ) : (
            <Button onClick={() => void send()} loading={busy}>
              Send code
            </Button>
          )}
        </>
      )}
    </SettingsSection>
  );
}

const LICENCE: Record<string, string> = { FULL: "Full", LITE: "Lite", GUEST: "Guest" };

export function AccountPage() {
  const { state, signOut } = useSession();
  const [changed, setChanged] = useState(false);
  if (state.status !== "ready") return null;
  const { governance, user, tenant } = state.me;
  const details = [
    ["Name", user.name],
    ["Email", user.email],
    ["Role", user.roleNames.join(", ")],
    ["Licence", LICENCE[user.licenseType.toUpperCase()] ?? user.licenseType],
    ["Organisation", tenant.name],
  ].filter(([, value]) => value);
  return (
    <>
      <PageHeader title="My account" description="Your details, and how you sign in." actions={<Button onClick={() => void signOut()}>Sign out</Button>} />
      <SettingsSection title="Your details" help="An administrator changes these.">
        <dl className="ga-details">
          {details.map(([label, value]) => (
            <Fragment key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </Fragment>
          ))}
        </dl>
      </SettingsSection>
      {governance?.passwordSignIn !== false ? (
        <SettingsSection title="Password" help="Your current password is asked for first.">
          {changed ? <p role="status">Your password is changed.</p> : null}
          <ChangePasswordForm onDone={() => setChanged(true)} />
        </SettingsSection>
      ) : null}
      {governance?.mobileSignIn ? <MobileSection /> : null}
    </>
  );
}

/** Shown instead of everything else while a password has expired (FR-009-37). */
export function PasswordDuePage() {
  const { reload, signOut } = useSession();
  return (
    <Centered>
      <h1>Change your password</h1>
      <p>Your password has expired. Choose a new one to go on.</p>
      <ChangePasswordForm onDone={() => void reload()} />
      <Button onClick={() => void signOut()}>Sign out</Button>
    </Centered>
  );
}
