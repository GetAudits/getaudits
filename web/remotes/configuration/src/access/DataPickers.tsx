import { Checkbox, SearchBox, Spinner } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { DEFAULT_LOCATION_QUERY, listHierarchyNodes, listLocations, type HierarchyNodeOut } from "../locations/locationsApi";
import { getLocation } from "./accessApi";

type Named = { id: string; name: string };

const toggle = (ids: string[], id: string, on: boolean) => (on ? [...new Set([...ids, id])] : ids.filter((x) => x !== id));

/** Names from the root down to a node, for example "Global Root / North". */
export function nodeTrail(node: HierarchyNodeOut, byId: Map<string, HierarchyNodeOut>): string {
  const names: string[] = [];
  const seen = new Set<string>();
  let current: HierarchyNodeOut | undefined = node;
  while (current && !seen.has(current.id)) {
    seen.add(current.id);
    names.unshift(current.name);
    current = current.parentId ? byId.get(current.parentId) : undefined;
  }
  return names.join(" / ");
}

type LocationProps = {
  radioName: string;
  value: string[];
  onChange: (ids: string[]) => void;
  /** Reports the names known so far, for the review step. */
  onNames: (names: Record<string, string>) => void;
};

/**
 * All locations, or specific ones found by search (FR-002-25). Search covers the company chosen
 * in the header; names of locations the set already holds are looked up one by one.
 */
export function LocationPicker({ radioName, value, onChange, onNames }: LocationProps) {
  const client = usePlatformClient();
  const [specific, setSpecific] = useState(value.length > 0);
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<Named[] | null>(null);
  const [names, setNames] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const missing = value.filter((id) => !(id in names));
    if (!missing.length) return;
    const abort = new AbortController();
    Promise.all(
      missing.map((id) =>
        getLocation(client, id, abort.signal).then(
          (l) => [id, l.name] as const,
          (err: unknown) => {
            if (isAbort(err)) throw err;
            return [id, "Archived or unavailable location"] as const;
          },
        ),
      ),
    ).then(
      (pairs) => setNames((n) => ({ ...n, ...Object.fromEntries(pairs) })),
      () => undefined,
    );
    return () => abort.abort();
  }, [client, value, names]);

  useEffect(() => onNames(names), [names, onNames]);

  useEffect(() => {
    if (!specific) return;
    const abort = new AbortController();
    setError(null);
    listLocations(client, { ...DEFAULT_LOCATION_QUERY, size: 25, search }, abort.signal).then(
      (page) => {
        setResults(page.items.map((l) => ({ id: l.id, name: l.name })));
        setNames((n) => ({ ...n, ...Object.fromEntries(page.items.map((l) => [l.id, l.name])) }));
      },
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [client, specific, search]);

  const chosen = value.map((id) => ({ id, name: names[id] ?? "Loading" }));
  const offered = (results ?? []).filter((r) => !value.includes(r.id));
  return (
    <fieldset className="ga-fieldset">
      <legend>Locations</legend>
      <label className="ga-check">
        <input
          type="radio"
          name={radioName}
          checked={!specific}
          onChange={() => {
            setSpecific(false);
            onChange([]);
          }}
        />{" "}
        All locations
      </label>
      <label className="ga-check">
        <input type="radio" name={radioName} checked={specific} onChange={() => setSpecific(true)} /> Specific locations
      </label>
      {specific ? (
        <>
          <p className="ga-hint">Search finds locations of the company chosen in the header.</p>
          <SearchBox label="Search locations" onSearch={setSearch} />
          {chosen.map((l) => (
            <Checkbox key={l.id} label={l.name} checked onChange={() => onChange(toggle(value, l.id, false))} />
          ))}
          {error ? <p className="ga-field__error">{error}</p> : null}
          {results === null && !error ? <Spinner label="Loading locations" /> : null}
          {offered.map((l) => (
            <Checkbox key={l.id} label={l.name} checked={false} onChange={() => onChange(toggle(value, l.id, true))} />
          ))}
        </>
      ) : null}
    </fieldset>
  );
}

type NodeProps = {
  value: string[];
  onChange: (ids: string[]) => void;
  onNames: (names: Record<string, string>) => void;
};

/** Hierarchy nodes: locations under any chosen node are included, now and later (FR-002-25). */
export function HierarchyPicker({ value, onChange, onNames }: NodeProps) {
  const client = usePlatformClient();
  const [nodes, setNodes] = useState<HierarchyNodeOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    listHierarchyNodes(client, abort.signal).then(setNodes, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [client]);
  const labels = useMemo(() => {
    const byId = new Map((nodes ?? []).map((n) => [n.id, n]));
    return (nodes ?? [])
      .map((n) => ({ id: n.id, name: nodeTrail(n, byId) }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [nodes]);
  useEffect(() => onNames(Object.fromEntries(labels.map((l) => [l.id, l.name]))), [labels, onNames]);
  return (
    <fieldset className="ga-fieldset">
      <legend>Hierarchy nodes</legend>
      <p className="ga-hint">Locations under a chosen node are included, now and when placed there later.</p>
      {error ? <p className="ga-field__error">{error}</p> : null}
      {nodes === null && !error ? <Spinner label="Loading hierarchy" /> : null}
      {labels.map((n) => (
        <Checkbox key={n.id} label={n.name} checked={value.includes(n.id)} onChange={(e) => onChange(toggle(value, n.id, e.target.checked))} />
      ))}
      {value
        .filter((id) => nodes && !nodes.some((n) => n.id === id))
        .map((id) => (
          <Checkbox
            key={id}
            label="Archived or unavailable node (kept until removed)"
            checked
            onChange={() => onChange(toggle(value, id, false))}
          />
        ))}
    </fieldset>
  );
}
