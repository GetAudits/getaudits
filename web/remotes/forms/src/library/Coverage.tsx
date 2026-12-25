type Part = { id: string; title: string; questionCount: number };

export const questionsOf = (n: number) => `${n} question${n === 1 ? "" : "s"}`;

/** What a checklist covers, to scale: a bar for each section, as wide as its share of the questions. */
export function CoverageBar({ sections }: { sections: Part[] | undefined }) {
  return (
    <span className="ga-forms-coverage" aria-hidden="true">
      {sections?.map((s) => (
        <span key={s.id} style={{ flexGrow: Math.max(s.questionCount, 1) }} />
      ))}
    </span>
  );
}
