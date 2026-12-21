import { Link } from "react-router";

type Props = {
  root: string;
  audit: { personSeenName?: string | null; groupName?: string | null; groupRef?: string | null };
};

/** The person seen and the group audit of an audit, when it has them (FR-009-26, FR-009-28). */
export function GroupAndPerson({ root, audit }: Props) {
  if (!audit.personSeenName && !audit.groupRef) return null;
  return (
    <p className="ga-audits-context">
      {audit.personSeenName ? (
        <span>
          <strong>Person seen:</strong> {audit.personSeenName}
        </span>
      ) : null}
      {audit.personSeenName && audit.groupRef ? " · " : null}
      {audit.groupRef ? (
        <span>
          <strong>Group audit:</strong> <Link to={`${root}groups/${audit.groupRef}`}>{audit.groupName ?? "Open the group"}</Link>
        </span>
      ) : null}
    </p>
  );
}
