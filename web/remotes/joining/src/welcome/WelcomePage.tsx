import { useCan, useHost } from "@getaudits/host-contract";
import { PageHeader } from "@getaudits/ui-kit";
import { Link, useSearchParams } from "react-router";
import { INVITE, STAFF } from "../features";

type Step = { to: string; title: string; text: string; go: string };

/** The first page after joining: what to do now, and only what this person may do (FR-033-04). */
export function WelcomePage({ root }: { root: string }) {
  const { session } = useHost();
  const [params] = useSearchParams();
  const kind = params.get("as");
  const staff = useCan(STAFF.view);
  const invite = useCan(INVITE);
  const audit = useCan("audit:portal:create");
  const actions = useCan("action:portal:view");
  const locations = useCan("location:portal:edit");
  const checklists = useCan("checklist:portal:edit");
  const steps: (Step | false)[] =
    kind === "staff"
      ? [staff && { to: "/support/overview", title: "Staff pages", text: "Customers, requests for help and announcements.", go: "Open" }]
      : [
          kind === "company" && invite && { to: `${root}team`, title: "Invite your team", text: "Each person chooses their own password.", go: "Invite" },
          kind === "company" && locations && { to: "/configuration/locations", title: "Add your locations", text: "The places you audit.", go: "Add" },
          kind === "company" && checklists && { to: "/forms/get-started", title: "Choose a checklist", text: "Start from a ready-made one, or write your own.", go: "Choose" },
          audit && { to: "/audits/start", title: "Start an audit", text: "Pick a location and a checklist, and answer as you walk.", go: "Start" },
          kind !== "company" && actions && { to: "/actions/mine", title: "Your actions", text: "Things you have been asked to put right.", go: "See them" },
        ];
  const shown: Step[] = [
    ...steps.filter((s): s is Step => Boolean(s)),
    { to: "/account", title: "Your account", text: "Your password, a second step at sign-in and where you are signed in.", go: "Open" },
  ];
  const first = session.name.split(" ")[0];
  return (
    <>
      <PageHeader title={first ? `You are in, ${first}` : "You are in"} description={kind === "company" ? "Your trial has started. Here is a good order to begin in." : "Here is where to begin."} />
      <ul className="jn-steps">
        {shown.map((s) => (
          <li key={s.to}>
            <div>
              <h2>{s.title}</h2>
              <p className="jn-muted">{s.text}</p>
            </div>
            <Link className="ga-button ga-button--secondary" to={s.to} aria-label={`${s.go}: ${s.title}`}>
              {s.go}
            </Link>
          </li>
        ))}
      </ul>
      <p>
        <Link to="/">Go to the start page</Link>
      </p>
    </>
  );
}
