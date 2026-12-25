const BANDS = [
  { key: "high", label: "90% and above" },
  { key: "mid", label: "70% to 89%" },
  { key: "low", label: "Below 70%" },
] as const;

/** How a group's audits split between the three score bands (023), the count in each part. */
export function ScoreSplit({ high, mid, low }: { high: number; mid: number; low: number }) {
  const counts = { high, mid, low };
  return (
    <span className="an-split">
      {BANDS.map(({ key, label }) => (
        <span key={key} className={counts[key] ? `an-split__part an-split__part--${key}` : "ga-visually-hidden"} style={counts[key] ? { flexGrow: counts[key] } : undefined}>
          <span className="ga-visually-hidden">{label}: </span>
          {counts[key]}
          <span className="ga-visually-hidden">. </span>
        </span>
      ))}
    </span>
  );
}

/** What the three colours mean, above the table that uses them. */
export function ScoreSplitKey() {
  return (
    <ul className="an-split-key" aria-label="Score bands">
      {BANDS.map(({ key, label }) => (
        <li key={key}>
          <span className={`an-split-key__mark an-split__part--${key}`} aria-hidden="true" />
          {label}
        </li>
      ))}
    </ul>
  );
}
