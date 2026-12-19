import { Checkbox, SelectField, TextField } from "@getaudits/ui-kit";
import { isChoice, questionLabel, type Question } from "../model";
import type { Editing } from "./edit";

/** Types a condition can compare with a number (FR-003-16). */
const NUMERIC = new Set(["number", "rating", "slider"]);

type Props = {
  editing: Editing;
  /** Questions before this one in reading order; only they can be conditions. */
  earlier: Question[];
  errors: Record<string, string>;
  idPrefix: string;
  onChange: (change: (e: Editing) => void) => void;
};

/** "Show this question": always, or when an earlier question has chosen answers or a value. */
export function ConditionEditor({ editing, earlier, errors, idPrefix, onChange }: Props) {
  const usable = earlier.filter((q) => isChoice(q) || NUMERIC.has(q.type));
  const cond = editing.q.condition;
  const source = cond ? usable.find((q) => q.id === cond.questionId) : undefined;

  const pick = (questionId: string) =>
    onChange((e) => {
      const q = usable.find((x) => x.id === questionId);
      if (!q) {
        e.q.condition = null;
        return;
      }
      if (isChoice(q)) e.q.condition = { questionId, anyOf: [] };
      else {
        e.q.condition = { questionId, compare: { op: "eq", value: 0 } };
        e.nums.compareValue = "";
      }
    });

  return (
    <fieldset className="ga-builder__list-editor">
      <legend>Condition</legend>
      <SelectField
        label="Show this question"
        value={source?.id ?? ""}
        options={[
          { value: "", label: "Always" },
          ...usable.map((q) => ({ value: q.id, label: `When ${questionLabel(q)} is answered` })),
        ]}
        hint={usable.length === 0 ? "Only a choice, number, rating or slider question before this one can control it." : undefined}
        onChange={(e) => pick(e.target.value)}
      />
      {source && isChoice(source) && cond?.anyOf && (
        <fieldset className="ga-builder__condition-answers">
          <legend>Answers that show it</legend>
          {(source.options ?? []).map((o) => (
            <Checkbox
              key={o.id}
              id={o === source.options?.[0] ? `${idPrefix}-condition` : undefined}
              label={o.label || "Untitled answer"}
              checked={cond.anyOf!.includes(o.id)}
              onChange={(e) => {
                const on = e.target.checked;
                onChange((x) => {
                  const now = x.q.condition?.anyOf ?? [];
                  x.q.condition = { questionId: source.id, anyOf: on ? [...now, o.id] : now.filter((id) => id !== o.id) };
                });
              }}
            />
          ))}
          {errors.condition && <p className="ga-field__error">{errors.condition}</p>}
        </fieldset>
      )}
      {source && !isChoice(source) && cond?.compare && (
        <div className="ga-builder__inline-add">
          <SelectField
            label="Comparison"
            value={cond.compare.op}
            options={[
              { value: "eq", label: "is" },
              { value: "gt", label: "is more than" },
              { value: "lt", label: "is less than" },
            ]}
            onChange={(e) => {
              const op = e.target.value as "eq" | "gt" | "lt";
              onChange((x) => {
                if (x.q.condition?.compare) x.q.condition = { ...x.q.condition, compare: { ...x.q.condition.compare, op } };
              });
            }}
          />
          <TextField
            id={`${idPrefix}-compareValue`}
            label="Value"
            type="number"
            step="any"
            value={editing.nums.compareValue ?? ""}
            error={errors.compareValue}
            onChange={(e) => {
              const value = e.target.value;
              onChange((x) => {
                x.nums.compareValue = value;
              });
            }}
          />
        </div>
      )}
    </fieldset>
  );
}
