import { Button, Dialog, ErrorPanel, Icon, Spinner, TextField } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { problemOf } from "../../api/errors";
import { TYPE_NAMES } from "../../shared/ChecklistContent";
import type { Favourites, FavouriteOut, FieldTypes } from "./api";
import type { Preset } from "./edit";

type Props = {
  sectionTitle: string;
  fieldTypes: { data: FieldTypes | null; error: string | null; loading: boolean; retry: () => void };
  favourites: Favourites;
  onPickType: (code: string) => void;
  onPickFavourite: (favourite: FavouriteOut) => void;
  /** Adds a single choice question with a saved answer set (018 FR-018-18). */
  onPickPreset: (preset: Preset) => void;
  onClose: () => void;
};

/** A plain mark for each field type, from the kit's icon set. */
const TYPE_ICONS: Record<string, string> = {
  datetime: "calendar",
  dropdown: "menu",
  email: "bell",
  "multiple-choice": "grid",
  number: "chart",
  phone: "bell",
  rating: "sparkle",
  slider: "chart",
  text: "form",
  "single-choice": "clipboard",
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

/**
 * The Add menu (FR-003-12, 20; 018 FR-018-18): saved answer sets first, the user's favourites
 * and the answer presets, each one click; then the ten field types with a mark and one line.
 */
export function Palette({ sectionTitle, fieldTypes, favourites, onPickType, onPickFavourite, onPickPreset, onClose }: Props) {
  const types = fieldTypes.data;
  return (
    <Dialog open title={`Add a question to ${sectionTitle}`} onClose={onClose} footer={<Button onClick={onClose}>Close</Button>}>
      <h3 className="ga-builder__palette-heading">Saved answer sets</h3>
      <h4 className="ga-builder__palette-subheading">Your favourites</h4>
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
      {types && types.presets.length > 0 ? (
        <>
          <h4 className="ga-builder__palette-subheading">Answer presets</h4>
          <ul className="ga-builder__presets" aria-label="Answer presets">
            {types.presets.map((p) => (
              <li key={p.name}>
                <Button size="sm" onClick={() => onPickPreset(p)} aria-label={`Add ${p.name} answers`}>
                  {p.name}
                </Button>
              </li>
            ))}
          </ul>
        </>
      ) : null}

      <h3 className="ga-builder__palette-heading">Field types</h3>
      {fieldTypes.loading ? (
        <Spinner label="Loading field types" />
      ) : fieldTypes.error || !types ? (
        <ErrorPanel title="Field types could not be loaded" message={fieldTypes.error ?? undefined} onRetry={fieldTypes.retry} />
      ) : (
        <ul className="ga-builder__palette" aria-label="Field types">
          {types.types.map((t) => (
            <li key={t.code}>
              <Button variant="ghost" className="ga-builder__palette-item" onClick={() => onPickType(t.code)}>
                <Icon name={TYPE_ICONS[t.code] ?? "form"} size={18} />
                <span>{t.name}</span>
                <span className="ga-forms-card__meta">{`: ${t.description}`}</span>
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}
