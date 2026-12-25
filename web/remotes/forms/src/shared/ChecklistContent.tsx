/** A checklist's content as stored: pages, sections, sub-sections and questions (003 T6). */
export type Option = {
  id: string;
  label: string;
  na?: boolean;
  score?: number | null;
  failed?: boolean;
  requirePhoto?: boolean;
  requireComment?: boolean;
};

/** What an auditor is asked for when they pick this answer, for example "photo and comment required". */
function promptOf(o: Option): string {
  const asks = [o.requirePhoto ? "photo" : "", o.requireComment ? "comment" : ""].filter(Boolean);
  return asks.length > 0 ? `${asks.join(" and ")} required` : "";
}
export type Question = { id: string; type: string; text: string; help?: string; required?: boolean; options?: Option[] };
export type Subsection = { id: string; title: string; help?: string; questions: Question[] };
export type Section = Subsection & { subsections?: Subsection[] };
export type Page = { id: string; title: string; sections: Section[] };
export type Content = { scoring?: boolean; pages: Page[] };

export const TYPE_NAMES: Record<string, string> = {
  datetime: "Date and time",
  dropdown: "Dropdown",
  email: "Email",
  "multiple-choice": "Multiple choice",
  number: "Number",
  phone: "Phone",
  rating: "Rating",
  slider: "Slider",
  text: "Text",
  "single-choice": "Single choice",
};

function QuestionView({ q }: { q: Question }) {
  return (
    <li className="ga-forms-preview__question">
      <span>{q.text || "Untitled question"}</span>
      {q.required ? <span> (mandatory)</span> : null}
      <span className="ga-forms-card__meta"> {TYPE_NAMES[q.type] ?? q.type}</span>
      {q.options && q.options.length > 0 ? (
        <ul className="ga-forms-preview__options">
          {q.options.map((o) => {
            const prompt = promptOf(o);
            return (
              <li key={o.id}>
                {o.label}
                {prompt ? <span className="ga-forms-card__meta">{` (${prompt})`}</span> : null}
              </li>
            );
          })}
        </ul>
      ) : null}
    </li>
  );
}

function SectionView({ s, level }: { s: Subsection & { subsections?: Subsection[] }; level: 3 | 4 }) {
  const Heading = level === 3 ? "h3" : "h4";
  return (
    <section id={`section-${s.id}`} tabIndex={-1} className="ga-forms-preview__section" aria-label={s.title || "Untitled section"}>
      <Heading>{s.title || "Untitled section"}</Heading>
      {s.help ? <p className="ga-forms-card__meta">{s.help}</p> : null}
      <ol>
        {s.questions.map((q) => (
          <QuestionView key={q.id} q={q} />
        ))}
      </ol>
      {s.subsections?.map((sub) => (
        <SectionView key={sub.id} s={sub} level={4} />
      ))}
    </section>
  );
}

/** Read-only view of a checklist, as an auditor would read it (FR-003-06). */
export function ChecklistContent({ content }: { content: Content }) {
  return (
    <>
      {content.pages.map((page) => (
        <section key={page.id} aria-label={page.title || "Untitled page"}>
          <h2>{page.title || "Untitled page"}</h2>
          {page.sections.map((s) => (
            <SectionView key={s.id} s={s} level={3} />
          ))}
        </section>
      ))}
    </>
  );
}
