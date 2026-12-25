import { Button, Checkbox, ErrorPanel, FilterBar, FilterButton, SelectField, type FilterChip } from "@getaudits/ui-kit";
import { DateRangeFilter } from "./DateRangeFilter";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { Options } from "../api/generated/analytics/types.gen";
import { defaultFilters, isIsoDate, MAX_DAYS, type Filters, type ListKey } from "./filters";
import { useFilters, useOptions } from "./useFilters";

type Choice = { id: string; name: string | null };

const GONE = "No longer available";

/** A list filter: a toolbar button whose popover holds a search box, "All" and one checkbox per choice. */
export function MultiPick({
  label,
  choices,
  chosen,
  onChange,
  onClose,
}: {
  label: string;
  choices: Choice[];
  chosen: string[];
  onChange: (ids: string[]) => void;
  /** Called when the popover closes; the toolbar applies its filters here (018). */
  onClose?: () => void;
}) {
  const [text, setText] = useState("");
  // Chosen items always stay listed, so a choice in use can be seen and undone; a chosen id the
  // service no longer offers is listed too (CodeAnt review, PR #363).
  const shown = useMemo(() => {
    const t = text.trim().toLowerCase();
    const known = new Set(choices.map((c) => c.id));
    const gone = chosen.filter((id) => !known.has(id));
    const missing = gone.map((id, i) => ({ id, name: gone.length > 1 ? `${GONE} (${i + 1})` : GONE }));
    const all = [...choices, ...missing];
    return t ? all.filter((c) => chosen.includes(c.id) || (c.name ?? "").toLowerCase().includes(t)) : all;
  }, [choices, chosen, text]);
  const summary = chosen.length === 0 ? "All" : chosen.length === 1 ? (choices.find((c) => c.id === chosen[0])?.name ?? "1 selected") : `${chosen.length} selected`;
  const toggle = (id: string) => onChange(chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id]);
  return (
    <FilterButton label={label} summary={summary} idle={chosen.length === 0} onClose={onClose}>
      <fieldset className="an-pick__panel">
        <legend className="ga-visually-hidden">{label}</legend>
        <label className="an-pick__search">
          <span className="ga-visually-hidden">Search {label.toLowerCase()}</span>
          <input className="ga-input" type="search" placeholder="Search" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <Checkbox label="All" checked={chosen.length === 0} onChange={() => onChange([])} />
        {shown.map((c) => (
          <Checkbox key={c.id} label={c.name ?? "Unnamed"} checked={chosen.includes(c.id)} onChange={() => toggle(c.id)} />
        ))}
        {shown.length === 0 ? <p className="an-pick__empty">Nothing matches.</p> : null}
      </fieldset>
    </FilterButton>
  );
}

/** Custom field values: pick a field and one of its answered values; each pair is one chip. */
function FieldPick({ options, chosen, onChange }: { options: Options; chosen: string[]; onChange: (v: string[]) => void }) {
  const [fieldId, setFieldId] = useState("");
  const box = useRef<HTMLDivElement>(null);
  // After a chip is removed its button is gone: focus the chip now in its place, the one before
  // it, or the field list, so focus never falls back to the page.
  const [refocus, setRefocus] = useState<number | null>(null);
  useLayoutEffect(() => {
    if (refocus === null || !box.current) return;
    const buttons = box.current.querySelectorAll<HTMLButtonElement>(".an-chip button");
    const target = buttons[refocus] ?? buttons[refocus - 1] ?? box.current.querySelector<HTMLSelectElement>("select");
    target?.focus();
    setRefocus(null);
  }, [refocus, chosen]);
  const field = options.fields.find((f) => f.id === fieldId);
  const nameOf = (pair: string) => {
    const [id, ...rest] = pair.split(":");
    const f = options.fields.find((x) => x.id === id);
    return `${f?.name ?? "Field"}: ${rest.join(":")}`;
  };
  if (options.fields.length === 0) return null;
  return (
    <div className="an-fields" ref={box}>
      <SelectField
        label="Custom field"
        value={fieldId}
        onChange={(e) => setFieldId(e.target.value)}
        options={[{ value: "", label: "Choose a field" }, ...options.fields.map((f) => ({ value: f.id, label: f.name ?? "Unnamed" }))]}
      />
      {field ? (
        <SelectField
          label={`${field.name ?? "Field"} value`}
          value=""
          onChange={(e) => {
            const pair = `${field.id}:${e.target.value}`;
            if (e.target.value && !chosen.includes(pair)) onChange([...chosen, pair]);
          }}
          options={[{ value: "", label: "Add a value" }, ...field.values.map((v) => ({ value: v, label: v }))]}
        />
      ) : null}
      {chosen.length ? (
        <ul className="an-chips" aria-label="Custom field values">
          {chosen.map((pair, index) => (
            <li key={pair} className="an-chip">
              {nameOf(pair)}
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  onChange(chosen.filter((p) => p !== pair));
                  setRefocus(index);
                }}
                aria-label={`Remove ${nameOf(pair)}`}
              >
                Remove
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

const LIST_LABELS: Record<ListKey, string> = {
  company: "Company",
  checklist: "Checklist",
  location: "Location",
  locationTag: "Location tag",
  personSeen: "Person seen",
  field: "Field",
};
const MORE_KEYS: ListKey[] = ["locationTag", "personSeen", "field"];

function moreOf(d: Filters): Pick<Filters, "locationTag" | "personSeen" | "field" | "failedOnly"> {
  return { locationTag: d.locationTag, personSeen: d.personSeen, field: d.field, failedOnly: d.failedOnly };
}

function invalidOf(d: Filters): boolean {
  if (!isIsoDate(d.from) || !isIsoDate(d.to)) return true;
  if (d.from > d.to) return true;
  return (Date.parse(d.to) - Date.parse(d.from)) / 86400000 + 1 > MAX_DAYS;
}

/**
 * The one filter toolbar of every analytics page (FR-007-01, 018 FR-018-09): Audit date, Company,
 * Checklist and Location buttons apply when their popover closes; the rest sit in More filters,
 * which applies with its Apply button. Applied filters show as chips with Clear all, and the page
 * address holds them (FR-007-02).
 */
export function FilterPanel() {
  const { filters, apply, reset, search, today } = useFilters();
  const options = useOptions();
  const [draft, setDraft] = useState<Filters>(filters);
  // A new address (a change, Clear all, back or forward) replaces the draft, except that a toolbar
  // filter applying keeps unapplied More filter choices in the draft (the phone sheet holds both).
  const keepMore = useRef(false);
  useEffect(() => {
    const keep = keepMore.current;
    keepMore.current = false;
    setDraft((d) => (keep ? { ...filters, ...moreOf(d) } : filters));
  }, [search]);
  // Popovers report their close after the last change has rendered, so read the latest draft.
  const latest = useRef(draft);
  latest.current = draft;
  const applyIfNew = (next: Filters) => {
    if (invalidOf(next) || JSON.stringify(next) === JSON.stringify(filters)) return false;
    apply(next);
    return true;
  };
  // A toolbar filter applies only the toolbar's choices; More filters wait for Apply (CodeAnt
  // review, PR #573).
  const commitToolbar = () => {
    keepMore.current = applyIfNew({ ...latest.current, ...moreOf(filters) });
  };
  const commitAll = () => {
    applyIfNew(latest.current);
  };

  const set = (key: ListKey) => (ids: string[]) => setDraft((d) => ({ ...d, [key]: ids }));
  // Any range the filters would refuse, not only a malformed one (CodeAnt review, PR #573).
  const badDate = invalidOf(filters);
  const data = options.data;
  const locations = useMemo(
    () => (data ? data.locations.filter((l) => draft.company.length === 0 || draft.company.includes(l.companyId)) : []),
    [data, draft.company],
  );
  // Choosing companies drops chosen locations of other companies, so the location list never
  // hides a location that is still being sent (CodeAnt review, PR #363).
  const setCompany = (ids: string[]) =>
    setDraft((d) => {
      if (!data || ids.length === 0) return { ...d, company: ids };
      const companyOf = new Map(data.locations.map((l) => [l.id, l.companyId]));
      const location = d.location.filter((id) => {
        const company = companyOf.get(id);
        return company === undefined || ids.includes(company);
      });
      return { ...d, company: ids, location };
    });
  const tagsDown = data ? data.unavailable.includes("platform") : false;

  const chips = useMemo(() => {
    const base = defaultFilters(today);
    const list: FilterChip[] = [];
    const drop = (patch: Partial<Filters>) => apply({ ...filters, ...patch });
    if (filters.from !== base.from || filters.to !== base.to) {
      list.push({ key: "date", label: `Audit date: ${filters.from} to ${filters.to}`, onRemove: () => drop({ from: base.from, to: base.to }) });
    }
    const named = (key: ListKey, id: string): string => {
      if (key === "field") {
        const [fid, ...rest] = id.split(":");
        return `${data?.fields.find((f) => f.id === fid)?.name ?? "Field"}: ${rest.join(":")}`;
      }
      const pool: Choice[] =
        key === "company" ? (data?.companies ?? []) :
        key === "checklist" ? (data?.checklists ?? []) :
        key === "location" ? (data?.locations ?? []) :
        key === "locationTag" ? (data?.locationTags ?? []) :
        (data?.peopleSeen ?? []);
      return `${LIST_LABELS[key]}: ${pool.find((c) => c.id === id)?.name ?? GONE}`;
    };
    for (const key of ["company", "checklist", "location", ...MORE_KEYS] as ListKey[]) {
      for (const id of filters[key]) {
        list.push({ key: `${key}-${id}`, label: named(key, id), onRemove: () => drop({ [key]: filters[key].filter((x) => x !== id) }) });
      }
    }
    if (filters.failedOnly) list.push({ key: "failed", label: "Failed only", onRemove: () => drop({ failedOnly: false }) });
    return list;
  }, [filters, data, today, apply]);
  const moreCount = MORE_KEYS.filter((k) => filters[k].length > 0).length + (filters.failedOnly ? 1 : 0);

  return (
    <>
      <FilterBar
        label="Analytics filters"
        chips={chips}
        onClear={reset}
        onApply={commitAll}
        onClearMore={() => setDraft((d) => ({ ...d, locationTag: [], personSeen: [], field: [], failedOnly: false }))}
        moreCount={moreCount}
        more={
          data ? (
            <>
              {data.locationTags.length || draft.locationTag.length || tagsDown ? (
                <MultiPick label="Location tag" choices={data.locationTags} chosen={draft.locationTag} onChange={set("locationTag")} />
              ) : null}
              {tagsDown ? <p className="an-notice">Location tags could not be loaded. Chosen tags still apply.</p> : null}
              {data.peopleSeen?.length || draft.personSeen.length ? (
                <MultiPick label="Person seen" choices={data.peopleSeen ?? []} chosen={draft.personSeen} onChange={set("personSeen")} />
              ) : null}
              <FieldPick options={data} chosen={draft.field} onChange={set("field")} />
              <Checkbox
                label="Failed only"
                hint="Only audits with at least one failed answer"
                checked={draft.failedOnly}
                onChange={(e) => {
                  const on = e.target.checked;
                  setDraft((d) => ({ ...d, failedOnly: on }));
                }}
              />
            </>
          ) : null
        }
      >
        <DateRangeFilter
          label="Audit date"
          from={draft.from}
          to={draft.to}
          maxDays={MAX_DAYS}
          today={today}
          onChange={(r) => setDraft((d) => ({ ...d, ...r }))}
          onClose={commitToolbar}
        />
        {data ? (
          <>
            <MultiPick label="Company" choices={data.companies} chosen={draft.company} onChange={setCompany} onClose={commitToolbar} />
            <MultiPick label="Checklist" choices={data.checklists} chosen={draft.checklist} onChange={set("checklist")} onClose={commitToolbar} />
            <MultiPick label="Location" choices={locations} chosen={draft.location} onChange={set("location")} onClose={commitToolbar} />
          </>
        ) : null}
      </FilterBar>
      {badDate ? (
        <p className="ga-field__error" role="alert">
          The dates in the address are not valid. Choose new dates or press Clear all.
        </p>
      ) : null}
      {options.status === "error" && !data ? (
        <ErrorPanel title="Filter lists could not be loaded" message={options.message} onRetry={options.reload} />
      ) : null}
    </>
  );
}
