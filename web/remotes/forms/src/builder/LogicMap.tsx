import { Button, EmptyState } from "@getaudits/ui-kit";
import { ConnectionMap } from "@getaudits/ui-parts/connection-map";
import { useMemo, useState } from "react";
import { logicMap } from "./logicMapModel";
import { allQuestions, questionLabel, type Content } from "./model";
import { conditionText } from "./SectionView";

/** The Logic tab (028): which answers bring up which question, and the ones that never can. */
export default function LogicMap({ content, editable, onOpen }: { content: Content; editable: boolean; onOpen: (questionId: string) => void }) {
  const map = useMemo(() => logicMap(content), [content]);
  const [chosen, setChosen] = useState<string | null>(null);
  const ids = map.columns.flatMap((c) => c.nodes.map((n) => n.id));
  // The first question that needs a fix opens by itself; otherwise the first on the map.
  const selected = chosen && ids.includes(chosen) ? chosen : ([...map.problems.keys()][0] ?? ids[0] ?? null);
  const q = allQuestions(content).find((x) => x.id === selected);
  if (!q) {
    return (
      <EmptyState
        title="Every question is always asked"
        description="To ask a question only after a certain answer, open its settings and choose when to show it. The connections then appear here."
      />
    );
  }
  const waiting = map.links.filter((l) => l.from === q.id).length;
  const why = map.problems.get(q.id);
  const broken = map.problems.size;
  return (
    <div className="ga-logic">
      {broken ? (
        <p className="ga-logic__problem" role="status">
          {broken === 1 ? "One question can never show." : `${broken} questions can never show.`} Choose it on the map to see why.
        </p>
      ) : null}
      <ConnectionMap
        label="Question logic"
        columns={map.columns}
        links={map.links}
        sentences={map.sentences}
        selected={q.id}
        onSelect={setChosen}
        details={
          <>
            <h2>{questionLabel(q)}</h2>
            <p>{conditionText(content, q) ?? "Always asked."}</p>
            {why ? <p className="ga-logic__problem">Can never show. {why}</p> : null}
            <p>{waiting === 0 ? "No question depends on it." : waiting === 1 ? "One question depends on it." : `${waiting} questions depend on it.`}</p>
            <Button size="sm" onClick={() => onOpen(q.id)}>
              {editable ? "Change the question" : "Show the question"}
            </Button>
          </>
        }
      />
      {map.alone ? <p className="ga-logic__alone">{map.alone === 1 ? "One more question is" : `${map.alone} more questions are`} always asked, with nothing depending on {map.alone === 1 ? "it" : "them"}.</p> : null}
    </div>
  );
}
