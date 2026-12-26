import { BrandMark, Button, Checkbox, Dialog, ErrorPanel, formatDate, FormRow, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { Pass, type PassProps } from "../shared/Pass";
import { personName, roleWords, whereWords } from "../shared/words";
import { ruleMet } from "./passwordRules";
import { joinCalls, type LookOut } from "./publicApi";
import "../joining.css";

export type Joined = { email: string; password: string; kind: LookOut["kind"] };

export type JoinPageProps = {
  /** Who this browser is signed in as, or null. */
  signedInAs?: string | null;
  /** Signs them out and keeps this page open. */
  onSignOut?: () => Promise<void> | void;
  /** Signs the new person in. The host does it, because a remote never holds a token. */
  onJoined?: (joined: Joined) => Promise<void> | void;
};

/** The part of the address after `#`. A browser never sends it to a server, so no log holds it. */
const linkFrom = (hash: string) => decodeURIComponent(hash.replace(/^#/, "")).trim();

/** What went wrong, in words, with what to do next. */
function explain(problem: ApiProblem): { title: string; text: string } {
  switch (problem.code) {
    case "not_recognised":
      return { title: "We do not recognise this link", text: "Part of it may be missing, or a newer invitation replaced it. Open the latest email again, or copy the whole address." };
    case "no_seats":
      return { title: "There is no free licence yet", text: "Your invitation is still good. Ask the person who invited you to free a licence or add one, then press Join again." };
    case "inviter_gone":
      return { title: "This invitation can no longer be used", text: "The person who sent it can no longer give this access. Ask someone else at the organisation to invite you again." };
    case "email_in_use":
    case "already_joined":
      return { title: "This address already has an account", text: "Sign in with it. If you have forgotten the password, you can reset it from the sign-in page." };
    case "too_many_tries":
      return { title: "Too many tries", text: "Wait a few minutes, then try again." };
    default:
      return { title: "That did not work", text: problem.message };
  }
}

function overWords(offer: LookOut): { title: string; text: string; strip: string } {
  const who = offer.invitedByName;
  switch (offer.state) {
    case "accepted":
      return { title: "You have already joined", text: "This invitation has been used. Sign in with the address it was sent to.", strip: "Used" };
    case "withdrawn":
      return { title: "This invitation was withdrawn", text: `Someone at ${offer.kind === "person" ? offer.companyName : "GetAudits"} took it back. If you think that is a mistake, ask ${who}.`, strip: "Withdrawn" };
    default:
      return { title: "This invitation has expired", text: `Ask ${who} to send it again. The new email has a new link.`, strip: "Expired" };
  }
}

const SignInLink = ({ children = "Go to sign in" }: { children?: ReactNode }) => (
  <a className="ga-button ga-button--secondary" href="/login">
    {children}
  </a>
);

function Frame({ pass, under, children }: { pass?: PassProps; under?: string; children: ReactNode }) {
  return (
    <div className="jn-join">
      <section className="jn-join__panel" aria-label="Your invitation">
        <BrandMark />
        <div className="jn-join__hang">{pass ? <Pass {...pass} /> : null}</div>
        {under ? <p className="jn-join__under">{under}</p> : null}
      </section>
      <main className="jn-join__main">
        <div className="jn-join__form">{children}</div>
      </main>
    </div>
  );
}

const Head = ({ title, children }: { title: string; children: ReactNode }) => (
  <div>
    <h1 className="jn-join__title">{title}</h1>
    <p className="jn-muted">{children}</p>
  </div>
);

function useLink(): string {
  const [link, setLink] = useState(() => linkFrom(window.location.hash));
  useEffect(() => {
    // A second link pasted into the same tab only changes the hash, which does not load the page again.
    const changed = () => setLink(linkFrom(window.location.hash));
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  return link;
}

/** The page behind the link in an invitation (FR-033-03, FR-033-16). */
export default function JoinPage({ signedInAs = null, onSignOut, onJoined }: JoinPageProps) {
  const link = useLink();
  const calls = useMemo(() => joinCalls(), []);
  const [offer, setOffer] = useState<LookOut | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setOffer(null);
    setProblem(null);
    calls.look(link || "missing", controller.signal).then(setOffer, (err: unknown) => {
      if (!isAbort(err)) setProblem(problemOf(err));
    });
    return () => controller.abort();
  }, [calls, link, attempt]);

  if (problem) {
    const said = explain(problem);
    return (
      <Frame>
        <Head title={said.title}>{said.text}</Head>
        <div className="jn-row">
          {problem.code === "not_recognised" ? null : (
            <Button variant="primary" onClick={() => setAttempt((a) => a + 1)}>
              Try again
            </Button>
          )}
          <SignInLink />
        </div>
      </Frame>
    );
  }
  if (!offer) {
    return (
      <Frame>
        <Spinner label="Reading your invitation" />
      </Frame>
    );
  }
  if (offer.state !== "waiting") {
    const over = overWords(offer);
    return (
      <Frame>
        <p className="jn-over">{over.strip}</p>
        <Head title={over.title}>{over.text}</Head>
        <div className="jn-row">
          <SignInLink />
        </div>
      </Frame>
    );
  }
  return <Accept key={link} link={link} offer={offer} accept={calls.accept} signedInAs={signedInAs} onSignOut={onSignOut} onJoined={onJoined} />;
}

type AcceptProps = JoinPageProps & { link: string; offer: LookOut; accept: ReturnType<typeof joinCalls>["accept"] };

function Accept({ link, offer, accept, signedInAs, onSignOut, onJoined }: AcceptProps) {
  const [first, setFirst] = useState(offer.firstName ?? "");
  const [last, setLast] = useState(offer.lastName ?? "");
  const [password, setPassword] = useState("");
  const [shown, setShown] = useState(false);
  const [terms, setTerms] = useState(false);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [joined, setJoined] = useState(false);
  const [notMe, setNotMe] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);

  const { kind, companyName, invitedByName } = offer;
  const email = offer.email ?? "";
  const organisation = kind === "staff" ? "GetAudits" : companyName;
  const rules = offer.passwordRules ?? [];
  const strong = rules.every((r) => ruleMet(r.code, password));
  const join = kind === "company" ? `Set up ${companyName}` : `Join ${organisation}`;
  const other = !joined && signedInAs && signedInAs.toLowerCase() !== email.toLowerCase() ? signedInAs : null;
  const until = offer.endsAt ? `until ${formatDate(offer.endsAt)}` : undefined;
  const pass: PassProps = {
    organisation,
    name: personName(first, last),
    role: roleWords(kind, offer.role),
    places: whereWords(kind, offer.locationNames),
    invitedBy: kind === "person" ? invitedByName : `${invitedByName}, GetAudits`,
    state: joined ? "active" : "waiting",
    status: joined ? ["Active", "from today"] : ["Waiting for you", until],
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setChecked(true);
    setProblem(null);
    if (!first.trim() || !last.trim() || !strong || !terms) return;
    setBusy(true);
    try {
      const made = await accept({ link, firstName: first.trim(), lastName: last.trim(), password, acceptTerms: true });
      setJoined(true);
      await onJoined?.({ email: made.email, password, kind: made.kind });
    } catch (err) {
      setProblem(problemOf(err));
      setBusy(false);
    }
  }

  if (other) {
    return (
      <Frame pass={pass}>
        <Head title="You are signed in as someone else">
          This browser is signed in as {other}. The invitation is for {email}.
        </Head>
        <div className="jn-row">
          <Button variant="primary" onClick={() => void onSignOut?.()}>
            Sign out and carry on
          </Button>
          <a className="ga-button ga-button--secondary" href="/">
            Stay signed in
          </a>
        </div>
      </Frame>
    );
  }
  if (joined) {
    return (
      <Frame pass={pass}>
        <Head title={`You are in, ${first.trim()}`}>Signing you in.</Head>
        <Spinner label="Signing you in" />
      </Frame>
    );
  }

  const said = problem && problem.code !== "weak_password" ? explain(problem) : null;
  const weak = checked && !strong ? "Choose a password that meets every rule." : problem?.code === "weak_password" ? problem.message : undefined;
  return (
    <Frame pass={pass} under={kind === "company" ? undefined : `This pass is only for ${email}. Nobody else can see your password.`}>
      <Head title={kind === "company" ? `Set up ${companyName} on GetAudits` : kind === "staff" ? "Welcome to the GetAudits team" : `${invitedByName} invited you to ${companyName}`}>
        {kind === "company"
          ? `${invitedByName} at GetAudits invited your company. Your ${offer.trialDays ?? 14} day trial starts when you finish, and no card is needed.`
          : kind === "staff"
            ? `${invitedByName} invited you. Choose a password, then add a second step.`
            : "Choose a password and you are in. It takes about a minute."}
      </Head>
      {offer.message ? (
        <blockquote className="jn-said">
          <p>{offer.message}</p>
          <footer>{invitedByName}</footer>
        </blockquote>
      ) : null}
      <div className="jn-lock">
        <p>
          <span className="jn-muted">You will sign in as</span> <strong>{email}</strong>
        </p>
        <Button size="sm" onClick={() => setNotMe(true)}>
          Not you?
        </Button>
      </div>
      {said ? <ErrorPanel title={said.title} message={said.text} /> : null}
      <form onSubmit={(e) => void submit(e)} aria-label={join} noValidate>
        {/* Password managers save the account under this address. */}
        <input type="hidden" name="username" autoComplete="username" value={email} />
        <FormRow>
          <TextField label="First name" autoComplete="given-name" maxLength={60} required value={first} error={checked && !first.trim() ? "Enter your first name." : undefined} onChange={(e) => setFirst(e.target.value)} />
          <TextField label="Last name" autoComplete="family-name" maxLength={60} required value={last} error={checked && !last.trim() ? "Enter your last name." : undefined} onChange={(e) => setLast(e.target.value)} />
        </FormRow>
        <div className="jn-password">
          <TextField label="Password" type={shown ? "text" : "password"} autoComplete="new-password" maxLength={256} required value={password} error={weak} onChange={(e) => setPassword(e.target.value)} />
          <Button className="jn-password__show" aria-pressed={shown} aria-label="Show password" onClick={() => setShown((s) => !s)}>
            {shown ? "Hide" : "Show"}
          </Button>
        </div>
        <ul className="jn-rules" aria-label="Rules for the password">
          {rules.map((r) => {
            const met = ruleMet(r.code, password);
            return (
              <li key={r.code} className={met ? "jn-rules__met" : undefined}>
                {r.text}
                <span className="ga-visually-hidden">{met ? ", done" : ", still needed"}</span>
              </li>
            );
          })}
        </ul>
        <Checkbox label="I accept the terms of use and the privacy notice" required checked={terms} error={checked && !terms ? "Accept the terms to join." : undefined} onChange={(e) => setTerms(e.target.checked)} />
        <Button type="submit" variant="primary" loading={busy}>
          {join}
        </Button>
      </form>
      <Dialog
        open={notMe}
        title="Not you?"
        onClose={() => setNotMe(false)}
        footer={
          <Button variant="primary" onClick={() => setNotMe(false)}>
            Close
          </Button>
        }
      >
        <p>
          This invitation only works for {email}. If it reached you by mistake, close this page and nothing happens. If you want to join with another address, ask {invitedByName} to invite that one.
        </p>
      </Dialog>
    </Frame>
  );
}
