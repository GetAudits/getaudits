import { Button, Dialog, ErrorPanel, Spinner, TextField } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { problemOf } from "../../api/errors";
import { TYPE_NAMES } from "../../shared/ChecklistContent";
import type { Favourites, FavouriteOut, FieldTypes } from "./api";

type Props = {
  sectionTitle: string;
  fieldTypes: { data: FieldTypes | null; error: string | null; loading: boolean; retry: () => void };
  favourites: Favourites;
  onPickType: (code: string) => void;
  onPickFavourite: (favourite: FavouriteOut) => void;
  onClose: () => void;
};

function FavouriteRow({ fav, favourites, onPick }: { fav: FavouriteOut; favourites: Favourites; onPick: () => void }) {
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState(fav.name);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Enter a name");
      return;
    }
    setBusy(true);
    try {
      await favourites.rename(fav.id, name.trim());
      setRenaming(false);
      setError(undefined);
    } catch (err) {
      setError(problemOf(err).message);
    } finally {
      setBusy(false);
    }
  };

  if (renaming) {
    return (
      <li className="ga-builder__favourite">
        <form noValidate onSubmit={submit} className="ga-builder__inline-add">
          <TextField label={`New name for ${fav.name}`} maxLength={100} value={name} error={error} onChange={(e) => setName(e.target.value)} autoFocus />
          <Button size="sm" type="submit" variant="primary" loading={busy}>
            Save name
          </Button>
          <Button size="sm" onClick={() => setRenaming(false)}>
            Cancel
          </Button>
        </form>
      </li>
    );
  }
  return (
    <li className="ga-builder__favourite">
      <Button variant="ghost" onClick={onPick} aria-label={`Add ${fav.name}`}>
        {`${fav.name}: ${TYPE_NAMES[fav.fieldType] ?? fav.fieldType}`}
      </Button>
      <Button size="sm" variant="ghost" aria-label={`Rename favourite ${fav.name}`} onClick={() => (setName(fav.name), setRenaming(true))}>
        Rename
      </Button>
      <Button
        size="sm"
        variant="ghost"
        aria-label={`Remove favourite ${fav.name}`}
        loading={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await favourites.remove(fav.id);
          } catch (err) {
            setError(problemOf(err).message);
            setBusy(false);
          }
        }}
      >
        Remove
      </Button>
      {error && <p className="ga-field__error">{error}</p>}
    </li>
  );
}

/** The ten field types and the user's favourites, for adding a question to a section (FR-003-12, 20). */
export function Palette({ sectionTitle, fieldTypes, favourites, onPickType, onPickFavourite, onClose }: Props) {
  return (
    <Dialog open title={`Add a question to ${sectionTitle}`} onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      {fieldTypes.loading ? (
        <Spinner label="Loading field types" />
      ) : fieldTypes.error || !fieldTypes.data ? (
        <ErrorPanel title="Field types could not be loaded" message={fieldTypes.error ?? undefined} onRetry={fieldTypes.retry} />
      ) : (
        <ul className="ga-builder__palette" aria-label="Field types">
          {fieldTypes.data.types.map((t) => (
            <li key={t.code}>
              <Button variant="ghost" className="ga-builder__palette-item" onClick={() => onPickType(t.code)}>
                <span>{t.name}</span>
                <span className="ga-forms-card__meta">{`: ${t.description}`}</span>
              </Button>
            </li>
          ))}
        </ul>
      )}
      <h3 className="ga-builder__palette-heading">Your favourites</h3>
      {favourites.loading ? (
        <Spinner label="Loading favourites" />
      ) : favourites.error ? (
        <ErrorPanel title="Favourites could not be loaded" message={favourites.error} onRetry={favourites.retry} />
      ) : (favourites.data ?? []).length === 0 ? (
        <p className="ga-forms-card__meta">No favourites yet. Save a question as a favourite from its settings.</p>
      ) : (
        <ul className="ga-builder__favourites" aria-label="Your favourites">
          {(favourites.data ?? []).map((fav) => (
            <FavouriteRow key={fav.id} fav={fav} favourites={favourites} onPick={() => onPickFavourite(fav)} />
          ))}
        </ul>
      )}
    </Dialog>
  );
}
