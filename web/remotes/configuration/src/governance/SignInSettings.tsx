import { useHost } from "@getaudits/host-contract";
import { Button, Checkbox, FormErrors, SelectField, SettingsSection, useToast } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { EXPIRY_OPTIONS, IDLE_OPTIONS, MAX_HOURS_OPTIONS, SECOND_STEP_OPTIONS, saveSignIn, type GovernanceOut, type SignInIn } from "./governanceApi";

// 009 T30 (FR-009-35 to 37; AC-009-13): how people sign in, saved on its own by the Owner, and
// never changed by Reset to defaults so a reset cannot lock anyone out.

const signInOf = (g: GovernanceOut): SignInIn => ({
  passwordSignIn: g.passwordSignIn ?? true,
  mobileSignIn: g.mobileSignIn ?? false,
  passwordExpiryDays: (g.passwordExpiryDays ?? 0) as SignInIn["passwordExpiryDays"],
  sessionIdleMinutes: (g.sessionIdleMinutes ?? 15) as SignInIn["sessionIdleMinutes"],
  sessionMaxHours: (g.sessionMaxHours ?? 0) as SignInIn["sessionMaxHours"],
  secondStepRule: g.secondStepRule ?? "nobody",
});

export function SignInSettings({
  saved,
  onSaved,
}: {
  saved: GovernanceOut;
  onSaved: (g: GovernanceOut) => void;
}) {
  const client = usePlatformClient();
  const toast = useToast();
  const { session } = useHost();
  const owner = session.owner === true;
  const [draft, setDraft] = useState<SignInIn>(() => signInOf(saved));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<SignInIn>) => setDraft((d) => ({ ...d, ...patch }));
  const noMethod = !draft.passwordSignIn && !draft.mobileSignIn;
  const changed = JSON.stringify(draft) !== JSON.stringify(signInOf(saved));
  // Mobile can be turned on only where text messages are set up; one already on can be turned off.
  const mobileBlocked = !saved.smsAvailable && !draft.mobileSignIn;
  const address = session.tenantCode
    ? `${window.location.origin}/login/${session.tenantCode}`
    : null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (noMethod) return;
    setBusy(true);
    setError(null);
    try {
      const out = await saveSignIn(client, draft);
      onSaved(out);
      setDraft(signInOf(out));
      toast.show({ message: "Sign-in settings saved.", tone: "success" });
    } catch (err) {
      setError(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Sign-in settings">
      <FormErrors
        errors={[
          ...(error ? [{ message: error }] : []),
          ...(noMethod ? [{ message: "Keep at least one sign-in method on." }] : []),
        ]}
      />
      <SettingsSection
        title="Sign-in"
        disabled={!owner || busy}
        help={
          <>
            {address ? (
              <p>
                {"Your organisation's sign-in address is "}
                <code>{address}</code>
                {". It shows only the methods turned on here."}
              </p>
            ) : null}
            <p>{`Passwords need at least ${saved.minPasswordLength ?? 10} characters, the same rule for every organisation.`}</p>
          </>
        }
      >
        <Checkbox
          label="Email and password"
          checked={draft.passwordSignIn}
          onChange={(e) => set({ passwordSignIn: e.target.checked })}
        />
        <Checkbox
          label="Mobile number and a one-time code"
          hint={
            mobileBlocked
              ? "Text messages are not set up for GetAudits yet, so this cannot be turned on."
              : "People verify their mobile number in My account first. A code lasts 5 minutes."
          }
          checked={draft.mobileSignIn}
          disabled={mobileBlocked}
          onChange={(e) => set({ mobileSignIn: e.target.checked })}
        />
        <SelectField
          label="Who needs a second step"
          hint="A code from an app on their phone, after the password. People you choose must set it up before they can go on. Set up your own first, in My account. Administrators are people with a Full licence."
          value={draft.secondStepRule ?? "nobody"}
          options={SECOND_STEP_OPTIONS}
          disabled={!draft.passwordSignIn}
          onChange={(e) => set({ secondStepRule: e.target.value as SignInIn["secondStepRule"] })}
        />
        <SelectField
          label="Password expiry"
          hint="People change an expired password the next time they sign in."
          value={String(draft.passwordExpiryDays)}
          options={EXPIRY_OPTIONS}
          disabled={!draft.passwordSignIn}
          onChange={(e) =>
            set({ passwordExpiryDays: Number(e.target.value) as SignInIn["passwordExpiryDays"] })
          }
        />
        <SelectField
          label="Sign out after no activity"
          hint="People see a warning a minute before. A change applies the next time each person opens or refreshes GetAudits."
          value={String(draft.sessionIdleMinutes)}
          options={IDLE_OPTIONS}
          onChange={(e) =>
            set({ sessionIdleMinutes: Number(e.target.value) as SignInIn["sessionIdleMinutes"] })
          }
        />
        <SelectField
          label="Sign in again at least every"
          hint="However active a person is. It applies at once to everyone who is signed in, you too."
          value={String(draft.sessionMaxHours)}
          options={MAX_HOURS_OPTIONS}
          onChange={(e) => set({ sessionMaxHours: Number(e.target.value) as SignInIn["sessionMaxHours"] })}
        />
      </SettingsSection>
      {owner ? (
        <div className="ga-save-bar">
          <Button type="submit" loading={busy} disabled={!changed || noMethod}>
            Save sign-in settings
          </Button>
        </div>
      ) : (
        <p>Only the owner changes how people sign in.</p>
      )}
    </form>
  );
}
