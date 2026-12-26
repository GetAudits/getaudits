export type PassProps = {
  organisation: string;
  name: string;
  role: string;
  places: string;
  invitedBy: string;
  state: "waiting" | "active" | "over";
  /** The strip at the foot, for example ["Waiting for you", "until 2 Jan 2027"]. */
  status: [string, string?];
};

function initials(name: string): string {
  const parts = name.split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts.at(-1)![0] : "")).toUpperCase() || "?";
}

/** An invitation drawn as a site pass: who you are, what you may do and where. It turns green on joining. */
export function Pass({ organisation, name, role, places, invitedBy, state, status }: PassProps) {
  return (
    <article className={`jn-pass jn-pass--${state}`} aria-label="Invitation">
      <p className="jn-pass__org">{organisation}</p>
      <div className="jn-pass__who">
        <span className="jn-pass__initials" aria-hidden="true">
          {initials(name)}
        </span>
        <p>
          <strong>{name || "Your name"}</strong>
          {role}
        </p>
      </div>
      <dl>
        <div>
          <dt>Places</dt>
          <dd>{places}</dd>
        </div>
        <div>
          <dt>Asked by</dt>
          <dd>{invitedBy}</dd>
        </div>
      </dl>
      <p className="jn-pass__status">
        <strong>{status[0]}</strong>
        <span>{status[1]}</span>
      </p>
    </article>
  );
}
