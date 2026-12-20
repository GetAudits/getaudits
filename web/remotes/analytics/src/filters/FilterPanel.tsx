import { Button, Checkbox, DateRangeField, ErrorPanel, FilterBar, SelectField } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import type { Options } from "../api/generated/analytics/types.gen";
import { isIsoDate, MAX_DAYS, type Filters, type ListKey } from "./filters";
import { useFilters, useOptions } from "./useFilters";

type Choice = { id: string; name: string | null };

/** A list filter: a disclosure with a search box, "All" and one checkbox per choice. */
function MultiPick({
  label,
  choices,
  chosen,
  onChange,
}: {
  label: string;
  choices: Choice[];
  chosen: string[];
  onChange: (ids: string[]) => void;
}) {
  const [text, setText] = useState("");
  const shown = useMemo(() => {
    const t = text.trim().toLowerCase();
    return t ? choices.filter((c) => (c.name ?? "").toLowerCase().includes(t)) : choices;
  }, [choices, text]);
  const summary = chosen.length === 0 ? "All" : chosen.length === 1 ? (choices.find((c) => c.id === chosen[0])?.name ?? "1 selected") : `${chosen.length} selected`;
  const toggle = (id: string) => onChange(chosen.includes(id) ? chosen.filter((x) => x !== id) : [...chosen, id]);
  return (
    <details className="an-pick">
      <summary className="an-pick__summary">
        {label}: <span className="an-pick__value">{summary}</span>
      </summary>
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
    </details>
  );
}

/** Custom field values: pick a field and one of its answered values; each pair is one chip. */
function FieldPick({ options, chosen, onChange }: { options: Options; chosen: string[]; onChange: (v: string[]) => void }) {
  const [fieldId, setFieldId] = useState("");
  const field = options.fields.find((f) => f.id === fieldId);
  const nameOf = (pair: string) => {
    const [id, ...rest] = pair.split(":");
    const f = options.fields.find((x) => x.id === id);
    return `${f?.name ?? "Field"}: ${rest.join(":")}`;
  };
  if (options.fields.length === 0) return null;
  return (
    <div className="an-fields">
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
          {chosen.map((pair) => (
            <li key={pair} className="an-chip">
              {nameOf(pair)}
              <Button variant="ghost" size="sm" onClick={() => onChange(chosen.filter((p) => p !== pair))} aria-label={`Remove ${nameOf(pair)}`}>
                Remove
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

/**
 * The one filter bar of every analytics page (FR-007-01): changes are a draft until Apply, which
 * writes them to the page address (FR-007-02); Reset returns to the defaults.
 */
export function FilterPanel() {
  const { filters, apply, reset, active, search } = useFilters();
  const options = useOptions();
  const [draft, setDraft] = useState<Filters>(filters);
  // A new address (Apply, Reset, back or forward) replaces the draft.
  useEffect(() => setDraft(filters), [search]);

  const set = (key: ListKey) => (ids: string[]) => setDraft((d) => ({ ...d, [key]: ids }));
  const badDate = !isIsoDate(draft.from) || !isIsoDate(draft.to);
  const tooLong = !badDate && (Date.parse(draft.to) - Date.parse(draft.from)) / 86400000 + 1 > MAX_DAYS;
  const invalid = badDate || draft.from > draft.to || tooLong;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!invalid) apply(draft);
  };
  const data = options.data;
  const locations = useMemo(
    () => (data ? data.locations.filter((l) => draft.company.length === 0 || draft.company.includes(l.companyId)) : []),
    [data, draft.company],
  );

  return (
    <FilterBar label="Analytics filters" activeCount={active} onClear={reset}>
      <form className="an-filters" onSubmit={submit}>
        <DateRangeField label="Audit date" from={draft.from} to={draft.to} maxDays={MAX_DAYS} onChange={(r) => setDraft((d) => ({ ...d, ...r }))} />
        {badDate ? (
          <p className="ga-field__error" role="alert">
            The dates in the address are not valid. Choose new dates or press Reset.
          </p>
        ) : null}
        {options.status === "error" && !data ? (
          <ErrorPanel title="Filter lists could not be loaded" message={options.message} onRetry={options.reload} />
        ) : null}
        {data ? (
          <>
            <MultiPick label="Company" choices={data.companies} chosen={draft.company} onChange={set("company")} />
            <MultiPick label="Checklist" choices={data.checklists} chosen={draft.checklist} onChange={set("checklist")} />
            <MultiPick label="Location" choices={locations} chosen={draft.location} onChange={set("location")} />
            {data.locationTags.length ? (
              <MultiPick label="Location tag" choices={data.locationTags} chosen={draft.locationTag} onChange={set("locationTag")} />
            ) : null}
            <FieldPick options={data} chosen={draft.field} onChange={set("field")} />
          </>
        ) : null}
        <Checkbox
          label="Failed only"
          hint="Only audits with at least one failed answer"
          checked={draft.failedOnly}
          onChange={(e) => setDraft((d) => ({ ...d, failedOnly: e.target.checked }))}
        />
        <div className="an-filters__actions">
          <Button type="submit" variant="primary" disabled={invalid}>
            Apply
          </Button>
          <Button type="button" variant="ghost" onClick={reset}>
            Reset
          </Button>
        </div>
      </form>
    </FilterBar>
  );
}
