import { useCallback, useEffect, useState } from "react";
import type { FormsClient } from "../../api/client";
import { problemOf, unwrap } from "../../api/errors";
import {
  archiveFavouriteApiFormsFavouritesFavouriteIdArchivePost,
  createFavouriteApiFormsFavouritesPost,
  fieldTypesApiFormsFieldTypesGet,
  listFavouritesApiFormsFavouritesGet,
  renameFavouriteApiFormsFavouritesFavouriteIdPut,
} from "../../api/generated/forms/sdk.gen";
import type { FavouriteOut, FieldTypeOut } from "../../api/generated/forms/types.gen";
import type { Preset } from "./edit";

export type { FavouriteOut, FieldTypeOut };

export type FieldTypes = { types: FieldTypeOut[]; presets: Preset[]; colours: string[] };

type Loaded<T> = { data: T | null; error: string | null; loading: boolean; retry: () => void };

/** The field types, answer presets and colours (FR-003-12, 15), loaded once per screen. */
export function useFieldTypes(client: FormsClient, enabled: boolean): Loaded<FieldTypes> {
  const [state, setState] = useState<{ data: FieldTypes | null; error: string | null; loading: boolean }>({
    data: null,
    error: null,
    loading: enabled,
  });
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true, error: null }));
    unwrap(fieldTypesApiFormsFieldTypesGet({ client, signal: controller.signal }))
      .then((out) => setState({ data: out as unknown as FieldTypes, error: null, loading: false }))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setState({ data: null, error: problemOf(err).message, loading: false });
      });
    return () => controller.abort();
  }, [client, enabled, tries]);
  const retry = useCallback(() => setTries((n) => n + 1), []);
  return { ...state, retry };
}

export type Favourites = Loaded<FavouriteOut[]> & {
  create: (name: string, fieldType: string, settings: Record<string, unknown>) => Promise<FavouriteOut>;
  rename: (id: string, name: string) => Promise<void>;
  remove: (id: string) => Promise<void>;
};

/** The user's saved fields (FR-003-20). */
export function useFavourites(client: FormsClient, enabled: boolean): Favourites {
  const [items, setItems] = useState<FavouriteOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    unwrap(listFavouritesApiFormsFavouritesGet({ client, signal: controller.signal }))
      .then((out) => {
        setItems(out);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(problemOf(err).message);
        setLoading(false);
      });
    return () => controller.abort();
  }, [client, enabled, tries]);

  const create = useCallback(
    async (name: string, fieldType: string, settings: Record<string, unknown>) => {
      const made = await unwrap(createFavouriteApiFormsFavouritesPost({ client, body: { name, fieldType, settings } }));
      setItems((list) => [...(list ?? []), made]);
      return made;
    },
    [client],
  );
  const rename = useCallback(
    async (id: string, name: string) => {
      const out = await unwrap(renameFavouriteApiFormsFavouritesFavouriteIdPut({ client, path: { favourite_id: id }, body: { name } }));
      setItems((list) => (list ?? []).map((f) => (f.id === id ? out : f)));
    },
    [client],
  );
  const remove = useCallback(
    async (id: string) => {
      await unwrap(archiveFavouriteApiFormsFavouritesFavouriteIdArchivePost({ client, path: { favourite_id: id } }));
      setItems((list) => (list ?? []).filter((f) => f.id !== id));
    },
    [client],
  );
  return { data: items, error, loading, retry: () => setTries((n) => n + 1), create, rename, remove };
}
