import { Button, Checkbox, Dialog, FormErrors, SelectField, TextArea, TextField } from "@getaudits/ui-kit";
import { useId, useState } from "react";
import { problemOf } from "../../api/errors";
import { TYPE_NAMES } from "../../shared/ChecklistContent";
import { INCIDENT_ROLES, isChoice, questionLabel, takesIncidentRole, type IncidentRole, type Question } from "../model";
import { finishEditing, startEditing, toFavouriteSettings, type Editing } from "./edit";
import type { FieldTypes } from "./api";
import { ConditionEditor } from "./ConditionEditor";
import { OptionsEditor } from "./OptionsEditor";
import { TypeSettings } from "./TypeSettings";

const MAX_LINKS = 5;
const MAX_COMMENTS = 50;

type Props = {
  mode: "add" | "edit";
  question: Question;
  /** Questions before this one in reading order, for its condition. */
  earlier: Question[];
  scoring: boolean;
  fieldTypes: FieldTypes;
  onSave: (question: Question) => void;
  onClose: () => void;
  /**
   * For an incident checklist, the roles other questions already carry (007 FR-007-34); absent
   * for an audit checklist, where questions carry no role.
   */
  incidentRolesTaken?: Map<IncidentRole, Question>;
  /** Saves the field under a name for this user; resolves when stored. */
  onSaveFavourite: (name: string, fieldType: string, settings: Record<string, unknown>) => Promise<void>;
};

/** Settings for one question: text, help, mandatory, default comments, links, type settings, answers. */
export function FieldDialog({ mode, question, earlier, scoring, fieldTypes, incidentRolesTaken, onSave, onClose, onSaveFavourite }: Props) {
  const idPrefix = `field-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [editing, setEditing] = useState<Editing>(() => startEditing(question));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [comment, setComment] = useState("");
  const [favName, setFavName] = useState<string | null>(null);
  const [favError, setFavError] = useState<string>();
  const [favBusy, setFavBusy] = useState(false);
  const [favSaved, setFavSaved] = useState(false);
  const q = editing.q;
  const typeName = TYPE_NAMES[q.type] ?? q.type;

  const change = (fn: (e: Editing) => void) =>
    setEditing((current) => {
      const next = { q: structuredClone(current.q), nums: { ...current.nums }, scores: { ...current.scores } };
      fn(next);
      return next;
    });

  const save = () => {
    const out = finishEditing(editing, scoring);
    if ("errors" in out) {
      setErrors(out.errors);
      return;
    }
    onSave(out.question);
  };

  const saveFavourite = async () => {
    const name = (favName ?? "").trim();
    if (!name) {
      setFavError("Enter a name");
      return;
    }
    const out = finishEditing(editing, scoring);
    if ("errors" in out) {
      setErrors(out.errors);
      return;
    }
    setFavBusy(true);
    try {
      await onSaveFavourite(name, out.question.type, toFavouriteSettings(out.question));
      setFavName(null);
      setFavError(undefined);
      setFavSaved(true);
    } catch (err) {
      setFavError(problemOf(err).message);
    } finally {
      setFavBusy(false);
    }
  };

  const summary = Object.entries(errors).map(([key, message]) => ({ message, field: `${idPrefix}-${key}` }));
  const comments = q.defaultComments ?? [];
  const links = q.links ?? [];

  return (
    <Dialog
      open
      size="lg"
      title={mode === "add" ? `Add ${typeName} question` : "Edit question"}
      onClose={onClose}
      footer={
        <div className="ga-actions">
          <Button variant="primary" onClick={save}>
            Save question
          </Button>
          {favName === null && (
            <Button onClick={() => (setFavName(""), setFavSaved(false))}>Save as favourite</Button>
          )}
          <Button onClick={onClose}>Cancel</Button>
        </div>
      }
    >
      <form
        noValidate
        className="ga-builder__field-form"
        onSubmit={(e) => {
          e.preventDefault();
          save();
        }}
      >
        <FormErrors errors={summary} />
        {mode === "edit" && <p className="ga-forms-card__meta">{`Field type: ${typeName}`}</p>}
        <TextArea
          id={`${idPrefix}-text`}
          label="Question"
          required
          rows={2}
          maxLength={2000}
          value={q.text ?? ""}
          error={errors.text}
          onChange={(e) => {
            const value = e.target.value;
            change((x) => {
              x.q.text = value;
            });
          }}
        />
        <TextArea
          label="Help text"
          hint="Shown to the auditor under the question."
          rows={2}
          maxLength={1000}
          value={q.help ?? ""}
          onChange={(e) => {
            const value = e.target.value;
            change((x) => {
              x.q.help = value;
            });
          }}
        />
        <Checkbox
          label="Mandatory"
          checked={q.required ?? false}
          onChange={(e) => {
            const value = e.target.checked;
            change((x) => {
              x.q.required = value;
            });
          }}
        />

        {incidentRolesTaken && takesIncidentRole(q.type) ? (
          <SelectField
            label="Incident role"
            hint="Incident analytics count incidents by these questions. Each role goes on one question."
            value={(q as { incidentRole?: IncidentRole | null }).incidentRole ?? ""}
            options={[
              { value: "", label: "None" },
              ...INCIDENT_ROLES.map((r) => {
                const other = incidentRolesTaken.get(r.value);
                return other
                  ? { value: r.value, label: `${r.label} (used by ${questionLabel(other)})`, disabled: true }
                  : { value: r.value, label: r.label };
              }),
            ]}
            onChange={(e) => {
              const role = (e.target.value || null) as IncidentRole | null;
              change((x) => {
                (x.q as { incidentRole?: IncidentRole | null }).incidentRole = role;
              });
            }}
          />
        ) : null}
        <TypeSettings editing={editing} errors={errors} idPrefix={idPrefix} onChange={change} />
        {isChoice(q) && (
          <OptionsEditor
            editing={editing}
            presets={fieldTypes.presets}
            colours={fieldTypes.colours}
            scoring={scoring}
            errors={errors}
            idPrefix={idPrefix}
            onChange={change}
          />
        )}

        <ConditionEditor editing={editing} earlier={earlier} errors={errors} idPrefix={idPrefix} onChange={change} />

        <fieldset className="ga-builder__list-editor">
          <legend>Default comments</legend>
          <p className="ga-forms-card__meta">Comments the auditor can pick instead of typing.</p>
          {comments.length > 0 && (
            <ul className="ga-forms-chips">
              {comments.map((c, i) => (
                <li key={`${c}-${i}`} className="ga-forms-badge">
                  {c}{" "}
                  <button
                    type="button"
                    className="ga-builder__chip-remove"
                    aria-label={`Remove comment ${c}`}
                    onClick={() =>
                      change((x) => {
                        x.q.defaultComments = (x.q.defaultComments ?? []).filter((_, j) => j !== i);
                      })
                    }
                  >
                    <span aria-hidden="true">×</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="ga-builder__inline-add">
            <TextField
              label="New default comment"
              maxLength={500}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  (e.currentTarget.form?.querySelector("[data-add-comment]") as HTMLButtonElement | null)?.click();
                }
              }}
            />
            <Button
              size="sm"
              data-add-comment
              disabled={!comment.trim() || comments.length >= MAX_COMMENTS}
              onClick={() => {
                const value = comment.trim();
                if (!value) return;
                change((x) => {
                  x.q.defaultComments = [...(x.q.defaultComments ?? []), value];
                });
                setComment("");
              }}
            >
              Add comment
            </Button>
          </div>
        </fieldset>

        <fieldset className="ga-builder__list-editor">
          <legend>Links</legend>
          <p className="ga-forms-card__meta">Up to five links the auditor can open, such as a policy.</p>
          {links.map((link, i) => (
            <div key={i} className="ga-builder__link-row">
              <TextField
                id={`${idPrefix}-link-${i}-label`}
                label={`Link ${i + 1} label`}
                maxLength={100}
                value={link.label}
                error={errors[`link-${i}-label`]}
                onChange={(e) => {
                  const value = e.target.value;
                  change((x) => {
                    x.q.links = (x.q.links ?? []).map((l, j) => (j === i ? { ...l, label: value } : l));
                  });
                }}
              />
              <TextField
                id={`${idPrefix}-link-${i}-url`}
                label={`Link ${i + 1} address`}
                type="url"
                inputMode="url"
                placeholder="https://"
                maxLength={2000}
                value={link.url}
                error={errors[`link-${i}-url`]}
                onChange={(e) => {
                  const value = e.target.value;
                  change((x) => {
                    x.q.links = (x.q.links ?? []).map((l, j) => (j === i ? { ...l, url: value } : l));
                  });
                }}
              />
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Remove link ${i + 1}`}
                onClick={() =>
                  change((x) => {
                    x.q.links = (x.q.links ?? []).filter((_, j) => j !== i);
                  })
                }
              >
                Remove
              </Button>
            </div>
          ))}
          <Button
            size="sm"
            disabled={links.length >= MAX_LINKS}
            onClick={() =>
              change((x) => {
                x.q.links = [...(x.q.links ?? []), { label: "", url: "" }];
              })
            }
          >
            Add link
          </Button>
        </fieldset>

        {favName !== null && (
          <fieldset className="ga-builder__list-editor">
            <legend>Save as favourite</legend>
            <TextField label="Favourite name" maxLength={100} value={favName} error={favError} onChange={(e) => setFavName(e.target.value)} />
            <div className="ga-actions">
              <Button size="sm" variant="primary" loading={favBusy} onClick={() => void saveFavourite()}>
                Save favourite
              </Button>
              <Button size="sm" onClick={() => setFavName(null)}>
                Cancel favourite
              </Button>
            </div>
          </fieldset>
        )}
        {favSaved && <p role="status">Saved as a favourite. Find it in the palette when adding a question.</p>}
      </form>
    </Dialog>
  );
}
