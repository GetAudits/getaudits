import { Button, Checkbox, SearchBox } from "@getaudits/ui-kit";
import { useState } from "react";
import type { Client } from "../api/generated/platform/client";
import { useResource } from "../shared/useResource";
import { plural } from "../shared/words";
import { findPlaces, type Place } from "./choices";

/** Finds locations by name, 20 at a time, and keeps those chosen while the search changes. */
export function LocationPicker({ client, value, onChange }: { client: Client; value: Place[]; onChange: (places: Place[]) => void }) {
  const [search, setSearch] = useState("");
  const found = useResource((signal) => findPlaces(client, search, signal), search);
  const items = found.data?.items ?? [];
  const chosen = new Set(value.map((p) => p.id));
  const shown = [...value, ...items.filter((p) => !chosen.has(p.id))];
  const more = (found.data?.total ?? 0) - items.length;
  return (
    <fieldset className="jn-places">
      <legend>Locations</legend>
      <p className="jn-muted">{value.length ? `${plural(value.length, "location")} chosen.` : "None chosen: they can work at every location their role allows."}</p>
      <SearchBox label="Find a location" defaultValue="" onSearch={setSearch} />
      <div className="jn-places__list">
        {shown.map((p) => (
          <Checkbox key={p.id} label={p.name} checked={chosen.has(p.id)} onChange={(e) => onChange(e.target.checked ? [...value, p] : value.filter((v) => v.id !== p.id))} />
        ))}
        {found.status === "error" ? (
          <p role="alert">
            {found.message} <Button size="sm" onClick={found.reload}>Try again</Button>
          </p>
        ) : null}
        {found.status === "ready" && !items.length ? <p className="jn-muted">No location has that name.</p> : null}
      </div>
      {more > 0 ? <p className="jn-muted">{more} more. Search to find them.</p> : null}
    </fieldset>
  );
}
