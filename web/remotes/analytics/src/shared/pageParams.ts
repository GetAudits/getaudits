import { useCallback } from "react";
import { useSearchParams } from "react-router";

/**
 * Page settings kept in the address next to the filters (FR-007-02), so a bookmark or the back
 * button restores the same view. Setting one goes back to the first page of results.
 */
export function useChoiceParam<T extends string>(name: string, allowed: readonly T[], fallback: T): [T, (value: T) => void] {
  const [params, setParams] = useSearchParams();
  const raw = params.get(name) ?? "";
  const value = (allowed as readonly string[]).includes(raw) ? (raw as T) : fallback;
  const set = useCallback(
    (next: T) =>
      setParams((current) => {
        const out = new URLSearchParams(current);
        if (next === fallback) out.delete(name);
        else out.set(name, next);
        out.delete("page");
        return out;
      }),
    [setParams, name, fallback],
  );
  return [value, set];
}

/** A free text page setting; empty removes it. */
export function useTextParam(name: string): [string, (value: string) => void] {
  const [params, setParams] = useSearchParams();
  const value = params.get(name) ?? "";
  const set = useCallback(
    (next: string) =>
      setParams((current) => {
        const out = new URLSearchParams(current);
        const text = next.trim();
        if (text) out.set(name, text);
        else out.delete(name);
        out.delete("page");
        return out;
      }),
    [setParams, name],
  );
  return [value, set];
}

/** A repeated page setting, for example the chosen auditors. */
export function useListParam(name: string): [string[], (values: string[]) => void] {
  const [params, setParams] = useSearchParams();
  const values = [...new Set(params.getAll(name).filter(Boolean))];
  const set = useCallback(
    (next: string[]) =>
      setParams((current) => {
        const out = new URLSearchParams(current);
        out.delete(name);
        for (const value of new Set(next)) out.append(name, value);
        out.delete("page");
        return out;
      }),
    [setParams, name],
  );
  return [values, set];
}

export type TableState = { page: number; size: number; sort: { key: string; direction: "asc" | "desc" } | null };

/** Page sizes a table takes from the address unless it names others; offer the same ones. */
export const TABLE_SIZES = [20, 50, 100];

/** Paging and sorting of a server table, from `page`, `size`, `sort` and `order` in the address. */
export function useTableParams(sortKeys: readonly string[], sizes: readonly number[] = TABLE_SIZES): [TableState, (next: TableState) => void] {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);
  const askedSize = Number.parseInt(params.get("size") ?? "", 10);
  const size = sizes.includes(askedSize) ? askedSize : sizes[0] ?? 20;
  const key = params.get("sort") ?? "";
  const order = params.get("order") === "asc" ? "asc" : "desc";
  const sort = sortKeys.includes(key) ? { key, direction: order as "asc" | "desc" } : null;
  const set = useCallback(
    (next: TableState) =>
      setParams((current) => {
        const out = new URLSearchParams(current);
        const writeOrDelete = (k: string, v: string | null) => (v === null ? out.delete(k) : out.set(k, v));
        writeOrDelete("page", next.page > 1 ? String(next.page) : null);
        writeOrDelete("size", next.size !== sizes[0] ? String(next.size) : null);
        writeOrDelete("sort", next.sort ? next.sort.key : null);
        writeOrDelete("order", next.sort ? next.sort.direction : null);
        return out;
      }),
    [setParams, sizes],
  );
  return [{ page, size, sort }, set];
}
