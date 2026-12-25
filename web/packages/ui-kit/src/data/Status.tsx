import type { ReactNode } from "react";

export type StatusTone = "ok" | "wait" | "bad" | "run" | "quiet";

/** A state as a coloured pill (023). The words carry the meaning; the colour only repeats it. */
export function Status({ tone = "quiet", children }: { tone?: StatusTone; children: ReactNode }) {
  return <span className={`ga-status ga-status--${tone}`}>{children}</span>;
}

/** The pill of a record that is active or archived. */
export function RecordStatus({ archived }: { archived: boolean }) {
  return archived ? <Status>Archived</Status> : <Status tone="ok">Active</Status>;
}

export type SwitchProps<K extends string> = {
  /** What the switch chooses, for example "Status". */
  label: string;
  options: { value: K; label: string }[];
  value: K;
  onChange: (value: K) => void;
};

/** Two to five views of one list, as joined buttons at the start of its toolbar (023). */
export function Switch<K extends string>({ label, options, value, onChange }: SwitchProps<K>) {
  return (
    <div className="ga-switch" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => (o.value === value ? undefined : onChange(o.value))}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Active records or archived ones; every list with an archive starts its toolbar with it. */
export function ArchiveSwitch({ archived, onChange }: { archived: boolean; onChange: (archived: boolean) => void }) {
  return (
    <Switch
      label="Status"
      options={[
        { value: "active", label: "Active" },
        { value: "archived", label: "Archived" },
      ]}
      value={archived ? "archived" : "active"}
      onChange={(v) => onChange(v === "archived")}
    />
  );
}
