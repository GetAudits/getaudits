import { FilterButton } from "@getaudits/ui-kit";
import { DateRangeField, type DateRange } from "./DateRangeField";

export type DateRangePreset = "today" | "7d" | "30d" | "quarter";

const PRESETS: { key: DateRangePreset; label: string }[] = [
  { key: "today", label: "Today" },
  { key: "7d", label: "Last 7 days" },
  { key: "30d", label: "Last 30 days" },
  { key: "quarter", label: "This quarter" },
];

const iso = (d: Date) => d.toISOString().slice(0, 10);

/** Today's date in the browser's own time zone, as YYYY-MM-DD. */
function localToday(): string {
  const now = new Date();
  return iso(new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())));
}

/** The range a preset means, ending on `today` (YYYY-MM-DD) and counting both ends. */
export function presetRange(preset: DateRangePreset, today: string = localToday()): DateRange {
  const end = new Date(`${today}T00:00:00Z`);
  const back = (days: number) => iso(new Date(end.getTime() - days * 86400000));
  switch (preset) {
    case "today":
      return { from: today, to: today };
    case "7d":
      return { from: back(6), to: today };
    case "30d":
      return { from: back(29), to: today };
    case "quarter": {
      const month = Math.floor(end.getUTCMonth() / 3) * 3;
      return { from: iso(new Date(Date.UTC(end.getUTCFullYear(), month, 1))), to: today };
    }
  }
}

export type DateRangeFilterProps = DateRange & {
  label: string;
  onChange: (range: DateRange) => void;
  /** The longest custom range allowed, in days. */
  maxDays?: number;
  /** Today as YYYY-MM-DD; defaults to the browser's date (tests pass a fixed day). */
  today?: string;
  align?: "start" | "end";
  /** Called when the popover closes. */
  onClose?: () => void;
};

/**
 * The analytics toolbar's date range button (screen standards 2; 018 T3), kept in this module
 * because only analytics filters by date, so the host does not carry it for every page: presets first, then a custom From and To.
 * Its button names the preset in use, or the two dates when none matches.
 */
export function DateRangeFilter({ label, from, to, onChange, maxDays, today, align, onClose }: DateRangeFilterProps) {
  const day = today ?? localToday();
  const current = PRESETS.find((p) => {
    const r = presetRange(p.key, day);
    return r.from === from && r.to === to;
  });
  const summary = current ? current.label : from && to ? `${from} to ${to}` : undefined;
  return (
    <FilterButton label={label} summary={summary} align={align} onClose={onClose}>
      <div className="ga-date-presets" role="group" aria-label="Presets">
        {PRESETS.map((p) => (
          <button
            key={p.key}
            type="button"
            className="ga-date-presets__item"
            aria-pressed={current?.key === p.key}
            onClick={() => onChange(presetRange(p.key, day))}
          >
            {p.label}
          </button>
        ))}
      </div>
      <DateRangeField label="Custom" from={from} to={to} maxDays={maxDays} onChange={onChange} />
    </FilterButton>
  );
}
