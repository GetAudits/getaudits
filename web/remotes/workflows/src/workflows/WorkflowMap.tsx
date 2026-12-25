import { ConnectionMap } from "@getaudits/ui-parts/connection-map";
import { useMemo, type ReactNode } from "react";
import type { Picks } from "../shared/picks";
import type { Problems, WorkflowDraft } from "./model";
import { workflowMap } from "./workflowMapModel";

const ABOUT: Record<string, string> = {
  approved: "Every level approved. The submission is complete, and its history keeps who approved it and when.",
  rejected: "Any level can reject. The approver must give a reason, it goes back to the submitter, and no later level is asked.",
};

/** The workflow drawn as steps (028). It edits the same draft as the form: a chosen level opens its own fields. */
export default function WorkflowMap({ draft, picks, problems, selected, onSelect, details, add, problem }: {
  draft: WorkflowDraft;
  picks: Picks;
  problems: Problems;
  selected: string;
  onSelect: (id: string) => void;
  details: ReactNode;
  add: ReactNode;
  problem: ReactNode;
}) {
  const map = useMemo(() => workflowMap(draft, picks, problems), [draft, picks, problems]);
  return (
    <div className="ga-workflows-map">
      <p className="ga-workflows-map__hint">Choose a step to change it. Levels run in order, and nobody approves their own submission.</p>
      <ConnectionMap label="Steps of this workflow" {...map} ordered detailsBelow selected={selected} onSelect={onSelect} details={details ?? <p>{ABOUT[selected]}</p>} />
      {problem}
      <div>{add}</div>
    </div>
  );
}
