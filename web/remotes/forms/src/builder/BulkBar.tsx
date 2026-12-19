import { Button, ConfirmDialog, Dialog, SelectField } from "@getaudits/ui-kit";
import { useState } from "react";
import { containers, dependentsOf, moveQuestionsTo, questionLabel, removeQuestions, setRequired, type Content, type MoveResult } from "./model";

type Props = {
  content: Content;
  selected: string[];
  edit: (change: (c: Content) => Content) => void;
  applyMove: (move: (c: Content) => MoveResult) => void;
  onClear: () => void;
  onDone: () => void;
};

const count = (n: number) => `${n} ${n === 1 ? "question" : "questions"}`;

/** Bulk edit of selected questions: mandatory, move to a section, remove (FR-003-18). */
export function BulkBar({ content, selected, edit, applyMove, onClear, onDone }: Props) {
  const [moving, setMoving] = useState(false);
  const [target, setTarget] = useState("");
  const [removing, setRemoving] = useState(false);
  const none = selected.length === 0;
  const dependents = removing ? dependentsOf(content, selected) : [];
  const options = containers(content).map((c) => ({ value: c.id, label: c.label }));

  return (
    <div className="ga-builder__bulk" role="group" aria-label="Bulk edit">
      <span>{`${selected.length} selected`}</span>
      <Button size="sm" disabled={none} onClick={() => edit((c) => setRequired(c, selected, true))}>
        Make mandatory
      </Button>
      <Button size="sm" disabled={none} onClick={() => edit((c) => setRequired(c, selected, false))}>
        Make optional
      </Button>
      <Button size="sm" disabled={none} onClick={() => (setTarget(options[0]?.value ?? ""), setMoving(true))}>
        Move selected
      </Button>
      <Button size="sm" variant="danger" disabled={none} onClick={() => setRemoving(true)}>
        Remove selected
      </Button>
      <Button size="sm" variant="ghost" onClick={onDone}>
        Done
      </Button>

      <Dialog
        open={moving}
        title={`Move ${count(selected.length)}`}
        onClose={() => setMoving(false)}
        footer={
          <div className="ga-actions">
            <Button
              variant="primary"
              onClick={() => {
                setMoving(false);
                if (target) applyMove((c) => moveQuestionsTo(c, selected, target));
              }}
            >
              Move
            </Button>
            <Button onClick={() => setMoving(false)}>Cancel</Button>
          </div>
        }
      >
        <SelectField label="Section" hint="They go to the end of the section, in their current order." value={target} options={options} onChange={(e) => setTarget(e.target.value)} />
      </Dialog>

      <ConfirmDialog
        open={removing}
        title={`Remove ${count(selected.length)}?`}
        tone="danger"
        confirmLabel="Remove"
        message={
          <>
            <p>The selected questions will be removed from the draft.</p>
            {dependents.length > 0 && (
              <p>{`These questions depend on them; their conditions will be cleared so they always show: ${dependents.map(questionLabel).join(", ")}.`}</p>
            )}
          </>
        }
        onCancel={() => setRemoving(false)}
        onConfirm={() => {
          edit((c) => removeQuestions(c, selected));
          setRemoving(false);
          onClear();
        }}
      />
    </div>
  );
}
