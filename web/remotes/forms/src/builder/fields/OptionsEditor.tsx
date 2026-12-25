import { Button, Checkbox, SelectField, TextField } from "@getaudits/ui-kit";
import { ReorderList, moveItem } from "@getaudits/ui-parts/reorder";
import { useState } from "react";
import { RowMenu } from "../../shared/RowMenu";
import { newId, type Option } from "../model";
import { applyPreset, type Editing, type Preset } from "./edit";

const MAX_OPTIONS = 100;

export const COLOUR_NAMES: Record<string, string> = {
  green: "Green",
  red: "Red",
  amber: "Amber",
  blue: "Blue",
  purple: "Purple",
  grey: "Grey",
};

type Props = {
  editing: Editing;
  presets: Preset[];
  colours: string[];
  scoring: boolean;
  errors: Record<string, string>;
  idPrefix: string;
  onChange: (change: (e: Editing) => void) => void;
};

/** Ordered answers with colour, score, failed, photo and comment flags, and N/A (FR-003-15). */
export function OptionsEditor({ editing, presets, colours, scoring, errors, idPrefix, onChange }: Props) {
  const [preset, setPreset] = useState("");
  const options = ("options" in editing.q ? editing.q.options : undefined) ?? [];

  const setOption = (id: string, change: Partial<Option>) =>
    onChange((e) => {
      if ("options" in e.q) e.q.options = (e.q.options ?? []).map((o) => (o.id === id ? { ...o, ...change } : o));
    });

  return (
    <fieldset className="ga-builder__options">
      <legend className="ga-visually-hidden">Answers</legend>
      <div className="ga-builder__preset">
        <SelectField
          label="Answer preset"
          hint={options.length ? "Using a preset replaces the answers below." : undefined}
          value={preset}
          placeholder="Choose a preset"
          options={presets.map((p) => ({ value: p.name, label: p.name }))}
          onChange={(e) => setPreset(e.target.value)}
        />
        <Button
          size="sm"
          disabled={!preset}
          onClick={() => {
            const chosen = presets.find((p) => p.name === preset);
            if (chosen) onChange((e) => applyPreset(e, chosen));
          }}
        >
          Use preset
        </Button>
      </div>
      {options.length === 0 ? (
        <p className="ga-forms-card__meta">No answers yet. Use a preset or add answers.</p>
      ) : (
        <ReorderList
          quiet
          label="Answers"
          items={options}
          getKey={(o) => o.id}
          getLabel={(o) => o.label?.trim() || "Untitled answer"}
          onMove={(from, to) =>
            onChange((e) => {
              if ("options" in e.q) e.q.options = moveItem(e.q.options ?? [], from, to);
            })
          }
          renderItem={(o, i, moves) => (
            <fieldset className="ga-builder__option" data-scored={scoring || undefined}>
              <legend className="ga-visually-hidden">{`Answer ${i + 1}`}</legend>
              <TextField label="Label" value={o.label ?? ""} maxLength={200} onChange={(e) => setOption(o.id, { label: e.target.value })} />
              <SelectField
                label="Colour"
                value={o.colour ?? "grey"}
                options={colours.map((c) => ({ value: c, label: COLOUR_NAMES[c] ?? c }))}
                onChange={(e) => setOption(o.id, { colour: e.target.value as Option["colour"] })}
              />
              {scoring && !o.na && (
                <TextField
                  id={`${idPrefix}-score-${o.id}`}
                  label="Score"
                  type="number"
                  min={0}
                  max={100}
                  step="any"
                  value={editing.scores[o.id] ?? ""}
                  error={errors[`score-${o.id}`]}
                  onChange={(e) => {
                    const value = e.target.value;
                    onChange((x) => {
                      x.scores[o.id] = value;
                    });
                  }}
                />
              )}
              {scoring && o.na ? <span /> : null}
              <span data-reorder-menu>
                <RowMenu
                  label={`Actions for answer ${i + 1}`}
                  items={[
                    ...(moves.up ? [{ label: "Move up", onSelect: moves.up }] : []),
                    ...(moves.down ? [{ label: "Move down", onSelect: moves.down }] : []),
                    {
                      label: `Remove answer ${i + 1}`,
                      tone: "danger" as const,
                      onSelect: () =>
                        onChange((e) => {
                          if ("options" in e.q) e.q.options = (e.q.options ?? []).filter((x) => x.id !== o.id);
                          delete e.scores[o.id];
                        }),
                    },
                  ]}
                />
              </span>
              <div className="ga-builder__option-rules">
              <Checkbox label="Failed" checked={o.failed ?? false} onChange={(e) => setOption(o.id, { failed: e.target.checked })} />
              <Checkbox label="Photo required" checked={o.requirePhoto ?? false} onChange={(e) => setOption(o.id, { requirePhoto: e.target.checked })} />
              <Checkbox label="Comment required" checked={o.requireComment ?? false} onChange={(e) => setOption(o.id, { requireComment: e.target.checked })} />
              <Checkbox
                label="N/A (not scored)"
                checked={o.na ?? false}
                onChange={(e) => setOption(o.id, { na: e.target.checked, ...(e.target.checked ? { failed: false } : {}) })}
              />
              </div>
            </fieldset>
          )}
        />
      )}
      <Button
        size="sm"
        disabled={options.length >= MAX_OPTIONS}
        onClick={() =>
          onChange((e) => {
            if (!("options" in e.q)) return;
            const id = newId();
            e.q.options = [
              ...(e.q.options ?? []),
              { id, label: "", colour: "grey", score: null, failed: false, na: false, requirePhoto: false, requireComment: false },
            ];
            e.scores[id] = "";
          })
        }
      >
        Add answer
      </Button>
    </fieldset>
  );
}
