import { AddHere, useMore } from "@getaudits/ui-parts/add-here";
import { useHost } from "@getaudits/host-contract";
import { Button, Checkbox, Dialog, FormErrors, SelectField, SidePanel, TextArea, TextField } from "@getaudits/ui-kit";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { problemOf } from "../../api/errors";
import { TYPE_NAMES } from "../../shared/ChecklistContent";
import { INCIDENT_ROLES, isChoice, questionLabel, takesIncidentRole, type IncidentRole, type Question } from "../model";
import { finishEditing, startEditing, toFavouriteSettings, type Editing } from "./edit";
import type { FieldTypes } from "./api";
import { ConditionEditor } from "./ConditionEditor";
import { IdPicker, type Named } from "./IdPicker";
import { PictureField } from "./PictureField";
import type { PictureApi } from "./pictures";
import { WhenItFails, type Picks } from "./WhenItFails";
import { OptionsEditor } from "./OptionsEditor";
import { TypeSettings } from "./TypeSettings";

const MAX_LINKS = 5;
const MAX_TAGS = 10;

/**
 * What the 019 settings need from the builder (FR-019-03, 05, 07): picture storage, the people and
 * roles to email, and the organisation's tags.
 */
export type QuestionExtras = { pictures: PictureApi; picks: Picks; tags: Named[]; onTagAdded: () => void };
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
  extras: QuestionExtras;
};

type Change = (fn: (e: Editing) => void) => void;

/** A group of settings that folds (018 FR-018-17); every group starts open. */
function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="ga-builder__group" open>
      <summary className="ga-builder__group-title">{title}</summary>
      <div className="ga-builder__group-body">{children}</div>
    </details>
  );
}

function useEditing(question: Question) {
  const [editing, setEditing] = useState<Editing>(() => startEditing(question));
  const change: Change = (fn) =>
    setEditing((current) => {
      const next = { q: structuredClone(current.q), nums: { ...current.nums }, scores: { ...current.scores } };
      fn(next);
      return next;
    });
  return { editing, change };
}

type FieldsProps = {
  editing: Editing;
  change: Change;
  errors: Record<string, string>;
  idPrefix: string;
  showType: boolean;
  earlier: Question[];
  scoring: boolean;
  fieldTypes: FieldTypes;
  incidentRolesTaken?: Map<IncidentRole, Question>;
  /** The last group, Details: the favourite controls. */
  details: ReactNode;
  extras: QuestionExtras;
};

/**
 * One question's settings in folding groups (018 FR-018-17): the question text, then Answers,
 * Help, Rules, Follow-up and Details. Shared by the add dialog and the settings panel.
 */
function QuestionFields({ editing, change, errors, idPrefix, showType, earlier, scoring, fieldTypes, incidentRolesTaken, details, extras }: FieldsProps) {
  const host = useHost();
  const [allTags, moreTag] = useMore(extras.tags);
  const [comment, setComment] = useState("");
  const q = editing.q;
  const typeName = TYPE_NAMES[q.type] ?? q.type;
  const comments = q.defaultComments ?? [];
  const links = q.links ?? [];
  return (
    <>
      {showType && <p className="ga-forms-card__meta">{`Field type: ${typeName}`}</p>}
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

      <div className="ga-builder__switches">
        <Checkbox
          label="Enabled"
          hint="A question that is off stays here but is left out when you publish."
          checked={q.enabled ?? true}
          onChange={(e) => {
            const value = e.target.checked;
            change((x) => {
              x.q.enabled = value;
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
      </div>

      <Group title="Answers">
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
      </Group>

      <Group title="Help">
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
        <PictureField
          picture={q.picture}
          api={extras.pictures}
          questionText={q.text ?? ""}
          onChange={(picture) =>
            change((x) => {
              x.q.picture = picture;
            })
          }
        />
      </Group>

      <Group title="Rules">
        <ConditionEditor editing={editing} earlier={earlier} errors={errors} idPrefix={idPrefix} onChange={change} />
        {isChoice(q) && (
          <WhenItFails
            q={q}
            picks={extras.picks}
            onChange={(fn) =>
              change((x) => {
                if (isChoice(x.q)) fn(x.q);
              })
            }
          />
        )}
      </Group>

      <Group title="Follow-up">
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
                  (e.currentTarget.closest(".ga-builder__list-editor")?.querySelector("[data-add-comment]") as HTMLButtonElement | null)?.click();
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
      </Group>

      <Group title="Details">
        <IdPicker
          label="Tags"
          hint="Up to 10 of your organisation's tags, to find and report on questions."
          items={allTags}
          max={MAX_TAGS}
          value={q.tagIds ?? []}
          onChange={(ids) =>
            change((x) => {
              x.q.tagIds = ids;
            })
          }
          action={(typed) => (
            <AddHere
              host={host}
              kind="tag"
              typed={typed}
              onAdded={(item) => {
                moreTag({ id: item.id, label: item.name });
                change((x) => {
                  x.q.tagIds = [...(x.q.tagIds ?? []), item.id];
                });
                extras.onTagAdded();
              }}
            />
          )}
        />
        {details}
      </Group>
    </>
  );
}

/** Save as favourite: a name, then the field's settings stored for this user (AC-003-09). */
function Favourite({
  current,
  onErrors,
  onSaveFavourite,
}: {
  current: () => ReturnType<typeof finishEditing>;
  onErrors: (errors: Record<string, string>) => void;
  onSaveFavourite: Props["onSaveFavourite"];
}) {
  const [favName, setFavName] = useState<string | null>(null);
  const [favError, setFavError] = useState<string>();
  const [favBusy, setFavBusy] = useState(false);
  const [favSaved, setFavSaved] = useState(false);
  const saveFavourite = async () => {
    const name = (favName ?? "").trim();
    if (!name) {
      setFavError("Enter a name");
      return;
    }
    const out = current();
    if ("errors" in out) {
      onErrors(out.errors);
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
  return (
    <>
      {favName === null ? (
        <Button size="sm" onClick={() => (setFavName(""), setFavSaved(false))}>
          Save as favourite
        </Button>
      ) : (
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
      {favSaved && <p role="status">Saved as a favourite. Find it in the Add menu when adding a question.</p>}
    </>
  );
}

/** Adding a question: its settings in a dialog, saved with Save question. */
export function FieldDialog({ mode, question, earlier, scoring, fieldTypes, incidentRolesTaken, onSave, onClose, onSaveFavourite, extras }: Props) {
  const idPrefix = `field-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const { editing, change } = useEditing(question);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const typeName = TYPE_NAMES[editing.q.type] ?? editing.q.type;

  const save = () => {
    const out = finishEditing(editing, scoring);
    if ("errors" in out) {
      setErrors(out.errors);
      return;
    }
    onSave(out.question);
  };

  const summary = Object.entries(errors).map(([key, message]) => ({ message, field: `${idPrefix}-${key}` }));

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
        <QuestionFields
          editing={editing}
          change={change}
          errors={errors}
          idPrefix={idPrefix}
          showType={mode === "edit"}
          earlier={earlier}
          scoring={scoring}
          fieldTypes={fieldTypes}
          incidentRolesTaken={incidentRolesTaken}
          extras={extras}
          details={<Favourite current={() => finishEditing(editing, scoring)} onErrors={setErrors} onSaveFavourite={onSaveFavourite} />}
        />
      </form>
    </Dialog>
  );
}

/**
 * Editing a question in the builder's properties panel (018 FR-018-17, AC-018-11): no dialog
 * and no Save press; each change that passes the checks goes into the draft, which saves itself.
 * A change that fails a check shows its message and is kept here until it is put right.
 */
/** The control that takes focus when the settings cover the list. */
export type PanelFocus = "close" | "previous" | "next";

export function QuestionPanel({
  place,
  focus,
  onStep,
  question,
  earlier,
  scoring,
  fieldTypes,
  incidentRolesTaken,
  onSave,
  onClose,
  onSaveFavourite,
  extras,
}: Omit<Props, "mode"> & {
  /** Where the question is in the checklist. */
  place: { at: number; of: number };
  focus: PanelFocus;
  /** Opens the question before (-1) or after (1). */
  onStep: (by: -1 | 1) => void;
}) {
  const idPrefix = `field-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const { editing, change } = useEditing(question);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const first = useRef(true);
  const save = useRef(onSave);
  save.current = onSave;
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    const out = finishEditing(editing, scoring);
    if ("errors" in out) {
      setErrors(out.errors);
      return;
    }
    setErrors({});
    save.current(out.question);
  }, [editing, scoring]);
  // Below 64rem the settings cover the list, so focus goes into them; a step keeps its button.
  useEffect(() => {
    const panel = document.querySelector(".ga-builder__settings--question");
    const step = focus === "close" ? null : panel?.querySelector<HTMLButtonElement>(`[data-step="${focus}"]:not(:disabled)`);
    if (step) step.focus();
    else if (focus !== "close" || window.matchMedia?.("(max-width: 64rem)").matches) panel?.querySelector<HTMLElement>(".ga-side-panel__close")?.focus();
  }, [focus]);

  return (
    <SidePanel
      title="Question settings"
      className="ga-builder__settings ga-builder__settings--question is-open"
      onClose={onClose}
      footer={
        <div className="ga-builder__steps">
          <Button data-step="previous" disabled={place.at <= 1} onClick={() => onStep(-1)}>
            Previous
          </Button>
          <Button data-step="next" disabled={place.at >= place.of} onClick={() => onStep(1)}>
            Next
          </Button>
          <Button variant="primary" onClick={onClose}>
            Done
          </Button>
        </div>
      }
    >
      <form noValidate className="ga-builder__field-form" onSubmit={(e) => e.preventDefault()}>
        <p className="ga-forms-card__meta">{`Question ${place.at} of ${place.of}. Changes save as you make them.`}</p>
        <QuestionFields
          editing={editing}
          change={change}
          errors={errors}
          idPrefix={idPrefix}
          showType
          earlier={earlier}
          scoring={scoring}
          fieldTypes={fieldTypes}
          incidentRolesTaken={incidentRolesTaken}
          extras={extras}
          details={<Favourite current={() => finishEditing(editing, scoring)} onErrors={setErrors} onSaveFavourite={onSaveFavourite} />}
        />
      </form>
    </SidePanel>
  );
}
