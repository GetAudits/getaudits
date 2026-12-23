/**
 * The builder's edits to a checklist draft, as pure functions (003 T13). Every function returns a
 * new content object and never changes its input, so the screen can keep history and autosave the
 * latest state. Moves that would place a question before the question it depends on are refused
 * here, as the server refuses them on save (BR-003-03, AC-003-05).
 */
import type {
  Content as ApiContent,
  DateTimeQuestion,
  DropdownQuestion,
  EmailQuestion,
  MultipleChoiceQuestion,
  NumberQuestion,
  Option,
  Page as ApiPage,
  PhoneQuestion,
  RatingQuestion,
  Section as ApiSection,
  SingleChoiceQuestion,
  SliderQuestion,
  Subsection as ApiSubsection,
  TextQuestion,
} from "../api/generated/forms/types.gen";

export type Question =
  | DateTimeQuestion
  | TextQuestion
  | NumberQuestion
  | EmailQuestion
  | PhoneQuestion
  | RatingQuestion
  | SliderQuestion
  | DropdownQuestion
  | SingleChoiceQuestion
  | MultipleChoiceQuestion;
export type ChoiceQuestion = DropdownQuestion | SingleChoiceQuestion | MultipleChoiceQuestion;
export type { Option };
export type Subsection = Omit<ApiSubsection, "questions"> & { questions?: Question[] };
export type Section = Omit<ApiSection, "questions" | "subsections"> & {
  questions?: Question[];
  subsections?: Subsection[];
};
export type Page = Omit<ApiPage, "sections"> & { sections?: Section[] };
export type Content = Omit<ApiContent, "pages"> & { pages: Page[] };

/** A move's outcome: the new content, or why it was refused. */
export type MoveResult = { content: Content } | { error: string };

export const CHOICE_TYPES = new Set(["dropdown", "single-choice", "multiple-choice"]);

export function isChoice(q: Question): q is ChoiceQuestion {
  return CHOICE_TYPES.has(q.type);
}

/** A new 32-character lowercase hex id (BR-003-06). */
export function newId(): string {
  return crypto.randomUUID().replace(/-/g, "");
}

const clone = <T>(value: T): T => structuredClone(value);

/** Every question in reading order: page, section, its questions, then its sub-sections. */
export function allQuestions(content: Content): Question[] {
  const out: Question[] = [];
  for (const page of content.pages) {
    for (const section of page.sections ?? []) {
      out.push(...(section.questions ?? []));
      for (const sub of section.subsections ?? []) out.push(...(sub.questions ?? []));
    }
  }
  return out;
}

export function countQuestions(page: Page): number {
  return (page.sections ?? []).reduce(
    (n, s) => n + (s.questions?.length ?? 0) + (s.subsections ?? []).reduce((m, x) => m + (x.questions?.length ?? 0), 0),
    0,
  );
}

export function questionLabel(q: Question): string {
  return q.text?.trim() || "Untitled question";
}

/** Ids of questions whose condition points at a question that is not earlier in reading order. */
export function brokenConditions(content: Content): string[] {
  const all = allQuestions(content);
  const known = new Set(all.map((q) => q.id));
  const seen = new Set<string>();
  const broken: string[] = [];
  for (const q of all) {
    const target = q.condition?.questionId;
    if (target && known.has(target) && !seen.has(target)) broken.push(q.id);
    seen.add(q.id);
  }
  return broken;
}

/** Accept `next` unless it breaks a condition that `before` did not already break. */
function checked(before: Content, next: Content): MoveResult {
  const old = new Set(brokenConditions(before));
  const fresh = brokenConditions(next).filter((qid) => !old.has(qid));
  if (fresh.length === 0) return { content: next };
  const all = allQuestions(next);
  const dependent = all.find((q) => q.id === fresh[0])!;
  const target = all.find((q) => q.id === dependent.condition?.questionId);
  return {
    error: `Not moved: "${questionLabel(dependent)}" depends on an earlier question, "${target ? questionLabel(target) : "unknown"}".`,
  };
}

function move<T>(list: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= list.length || to >= list.length) return list;
  const next = list.slice();
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item as T);
  return next;
}

function newSection(title: string): Section {
  return { id: newId(), title, help: "", questions: [], subsections: [] };
}

// Pages

export function addPage(content: Content): Content {
  const next = clone(content);
  next.pages.push({ id: newId(), title: `Page ${next.pages.length + 1}`, sections: [newSection("Section 1")] });
  return next;
}

export function updatePage(content: Content, pageId: string, change: { title: string }): Content {
  return { ...content, pages: content.pages.map((p) => (p.id === pageId ? { ...p, ...change } : p)) };
}

export function movePage(content: Content, from: number, to: number): MoveResult {
  return checked(content, { ...content, pages: move(content.pages, from, to) });
}

export function removePage(content: Content, pageId: string): Content {
  if (content.pages.length <= 1) throw new Error("A checklist needs at least one page.");
  return clearConditions({ ...content, pages: content.pages.filter((p) => p.id !== pageId) });
}

// Sections and sub-sections ("containers" hold questions)

export type Placed = { page: Page; container: Section | Subsection; parent: Section | null };

export function containerOf(content: Content, containerId: string): Placed | null {
  for (const page of content.pages) {
    for (const section of page.sections ?? []) {
      if (section.id === containerId) return { page, container: section, parent: null };
      for (const sub of section.subsections ?? []) {
        if (sub.id === containerId) return { page, container: sub, parent: section };
      }
    }
  }
  return null;
}

/** Every section and sub-section, in reading order, with a label for pickers. */
export function containers(content: Content): { id: string; label: string; pageId: string }[] {
  const out: { id: string; label: string; pageId: string }[] = [];
  for (const page of content.pages) {
    for (const s of page.sections ?? []) {
      const section = s.title?.trim() || "Untitled section";
      const where = `${page.title?.trim() || "Untitled page"}: ${section}`;
      out.push({ id: s.id, label: where, pageId: page.id });
      for (const sub of s.subsections ?? []) {
        out.push({ id: sub.id, label: `${where}: ${sub.title?.trim() || "Untitled sub-section"}`, pageId: page.id });
      }
    }
  }
  return out;
}

/** Apply `edit` to a copy of the content; it may change sections in place. */
function editing(content: Content, edit: (copy: Content) => void): Content {
  const next = clone(content);
  edit(next);
  return next;
}

export function addSection(content: Content, pageId: string): Content {
  return editing(content, (c) => {
    const page = c.pages.find((p) => p.id === pageId);
    if (!page) return;
    page.sections = [...(page.sections ?? []), newSection(`Section ${(page.sections?.length ?? 0) + 1}`)];
  });
}

export function addSubsection(content: Content, sectionId: string): Content {
  const placed = containerOf(content, sectionId);
  if (placed?.parent) throw new Error("Sub-sections go one level deep.");
  return editing(content, (c) => {
    const section = containerOf(c, sectionId)?.container as Section | undefined;
    if (!section) return;
    const subs = section.subsections ?? [];
    section.subsections = [...subs, { id: newId(), title: `Sub-section ${subs.length + 1}`, help: "", questions: [] }];
  });
}

export function updateContainer(content: Content, containerId: string, change: { title?: string; help?: string }): Content {
  return editing(content, (c) => {
    const found = containerOf(c, containerId);
    if (found) Object.assign(found.container, change);
  });
}

/** Move a section within its page, or a sub-section within its section (`parentId`). */
export function moveContainer(content: Content, parentId: string, from: number, to: number): MoveResult {
  const next = editing(content, (c) => {
    const page = c.pages.find((p) => p.id === parentId);
    if (page) {
      page.sections = move(page.sections ?? [], from, to);
      return;
    }
    const section = containerOf(c, parentId)?.container as Section | undefined;
    if (section) section.subsections = move(section.subsections ?? [], from, to);
  });
  return checked(content, next);
}

export function removeContainer(content: Content, containerId: string): Content {
  return clearConditions(
    editing(content, (c) => {
      for (const page of c.pages) {
        page.sections = (page.sections ?? []).filter((s) => s.id !== containerId);
        for (const s of page.sections) s.subsections = (s.subsections ?? []).filter((x) => x.id !== containerId);
      }
    }),
  );
}

// Questions

function eachContainer(c: Content, fn: (container: Section | Subsection) => void) {
  for (const page of c.pages) {
    for (const s of page.sections ?? []) {
      fn(s);
      for (const sub of s.subsections ?? []) fn(sub);
    }
  }
}

/** Questions under the given ids (questions, sections, sub-sections or pages). */
function questionsUnder(content: Content, ids: readonly string[]): Set<string> {
  const wanted = new Set(ids);
  const out = new Set<string>();
  for (const page of content.pages) {
    const wholePage = wanted.has(page.id);
    for (const s of page.sections ?? []) {
      const wholeSection = wholePage || wanted.has(s.id);
      for (const q of s.questions ?? []) if (wholeSection || wanted.has(q.id)) out.add(q.id);
      for (const sub of s.subsections ?? []) {
        for (const q of sub.questions ?? []) if (wholeSection || wanted.has(sub.id) || wanted.has(q.id)) out.add(q.id);
      }
    }
  }
  return out;
}

/** Questions outside `ids` whose condition depends on a question inside them (FR-003-17). */
export function dependentsOf(content: Content, ids: readonly string[]): Question[] {
  const removed = questionsUnder(content, ids);
  return allQuestions(content).filter((q) => !removed.has(q.id) && q.condition && removed.has(q.condition.questionId));
}

/** Clear conditions that point at questions no longer in the content. */
function clearConditions(content: Content): Content {
  const present = new Set(allQuestions(content).map((q) => q.id));
  return editing(content, (c) =>
    eachContainer(c, (box) => {
      for (const q of box.questions ?? []) if (q.condition && !present.has(q.condition.questionId)) q.condition = null;
    }),
  );
}

export function removeQuestions(content: Content, ids: readonly string[]): Content {
  const gone = new Set(ids);
  return clearConditions(
    editing(content, (c) =>
      eachContainer(c, (box) => {
        box.questions = (box.questions ?? []).filter((q) => !gone.has(q.id));
      }),
    ),
  );
}

export function findQuestion(content: Content, questionId: string): { question: Question; containerId: string; index: number } | null {
  let found: { question: Question; containerId: string; index: number } | null = null;
  eachContainer(content, (box) => {
    const index = (box.questions ?? []).findIndex((q) => q.id === questionId);
    if (index >= 0 && !found) found = { question: box.questions![index]!, containerId: box.id, index };
  });
  return found;
}

/** Move a question to `index` in a section or sub-section (the same one or another). */
export function moveQuestion(content: Content, questionId: string, containerId: string, index: number): MoveResult {
  const at = findQuestion(content, questionId);
  if (!at) return { content };
  const next = editing(content, (c) => {
    let moving: Question | undefined;
    eachContainer(c, (box) => {
      const i = (box.questions ?? []).findIndex((q) => q.id === questionId);
      if (i >= 0) moving = box.questions!.splice(i, 1)[0];
    });
    const target = containerOf(c, containerId)?.container;
    if (!moving || !target) return;
    const list = target.questions ?? [];
    list.splice(Math.max(0, Math.min(index, list.length)), 0, moving);
    target.questions = list;
  });
  return checked(content, next);
}

/**
 * Move several questions to the end of one section, in reading order (FR-003-18). Questions already
 * there keep their place. Refused as a whole if any condition would point at a later question.
 */
export function moveQuestionsTo(content: Content, ids: readonly string[], containerId: string): MoveResult {
  const target = containerOf(content, containerId)?.container;
  if (!target) return { content };
  const already = new Set((target.questions ?? []).map((q) => q.id));
  const chosen = new Set(ids.filter((id) => !already.has(id)));
  const moving = allQuestions(content).filter((q) => chosen.has(q.id));
  const next = editing(content, (c) => {
    eachContainer(c, (box) => {
      box.questions = (box.questions ?? []).filter((q) => !chosen.has(q.id));
    });
    const box = containerOf(c, containerId)!.container;
    box.questions = [...(box.questions ?? []), ...structuredClone(moving)];
  });
  return checked(content, next);
}

/** A copy placed right after the question, with new ids for it and its options. */
export function duplicateQuestion(content: Content, questionId: string): Content {
  return editing(content, (c) =>
    eachContainer(c, (box) => {
      const list = box.questions ?? [];
      const i = list.findIndex((q) => q.id === questionId);
      if (i < 0) return;
      const copy = clone(list[i]!);
      copy.id = newId();
      // A role belongs to one question (FR-007-34), so a copy starts without it.
      if ("incidentRole" in copy) delete copy.incidentRole;
      if (isChoice(copy)) copy.options = (copy.options ?? []).map((o) => ({ ...o, id: newId() }));
      list.splice(i + 1, 0, copy);
    }),
  );
}

/** Add a question at the end of a section or sub-section (used by the field dialogs). */
export function addQuestion(content: Content, containerId: string, question: Question): Content {
  return editing(content, (c) => {
    const box = containerOf(c, containerId)?.container;
    if (box) box.questions = [...(box.questions ?? []), question];
  });
}

/**
 * Replace a question in place, keeping its id and position. Conditions on its answers drop answers
 * that no longer exist, and a condition left with none is cleared.
 */
export function replaceQuestion(content: Content, question: Question): Content {
  const answers = isChoice(question) ? new Set((question.options ?? []).map((o) => o.id)) : null;
  return editing(content, (c) =>
    eachContainer(c, (box) => {
      box.questions = (box.questions ?? []).map((q) => {
        if (q.id === question.id) return question;
        const cond = q.condition;
        if (cond?.questionId !== question.id || !cond.anyOf) return q;
        const kept = answers ? cond.anyOf.filter((id) => answers.has(id)) : [];
        return { ...q, condition: kept.length ? { ...cond, anyOf: kept } : null };
      });
    }),
  );
}

export function setRequired(content: Content, ids: readonly string[], required: boolean): Content {
  const chosen = new Set(ids);
  return editing(content, (c) =>
    eachContainer(c, (box) => {
      for (const q of box.questions ?? []) if (chosen.has(q.id)) q.required = required;
    }),
  );
}

export type QuestionFilter = {
  search?: string;
  type?: string;
  mandatory?: boolean;
  failed?: boolean;
  /** 019 FR-019-07: questions with this tag. */
  tag?: string;
  /** 019 FR-019-01: View menu "Show disabled questions" turned off. */
  hideDisabled?: boolean;
};

/** Ids of questions that match, or null when no filter is set (FR-003-19). */
export function filterQuestions(content: Content, f: QuestionFilter): Set<string> | null {
  const search = f.search?.trim().toLowerCase() ?? "";
  if (!search && !f.type && !f.mandatory && !f.failed && !f.tag && !f.hideDisabled) return null;
  return new Set(
    allQuestions(content)
      .filter(
        (q) =>
          (!search || (q.text ?? "").toLowerCase().includes(search)) &&
          (!f.type || q.type === f.type) &&
          (!f.mandatory || q.required === true) &&
          (!f.failed || (isChoice(q) && (q.options ?? []).some((o) => o.failed))) &&
          (!f.tag || (q.tagIds ?? []).includes(f.tag)) &&
          (!f.hideDisabled || q.enabled !== false),
      )
      .map((q) => q.id),
  );
}

/** Incident roles a single choice or dropdown question can carry (007 FR-007-34). */
export type IncidentRole = "category" | "severity" | "classification";
export const INCIDENT_ROLES: { value: IncidentRole; label: string }[] = [
  { value: "category", label: "Category" },
  { value: "severity", label: "Severity" },
  { value: "classification", label: "Initial classification" },
];

/** Whether a question type can carry an incident role. */
export const takesIncidentRole = (type: string): boolean => type === "single-choice" || type === "dropdown";

/** The role of each question that has one, by role, leaving out `exceptId`. */
export function takenRoles(content: Content, exceptId?: string): Map<IncidentRole, Question> {
  const taken = new Map<IncidentRole, Question>();
  for (const q of allQuestions(content)) {
    const role = (q as { incidentRole?: IncidentRole | null }).incidentRole;
    if (role && q.id !== exceptId) taken.set(role, q);
  }
  return taken;
}

/**
 * Sets the checklist kind. An audit checklist cannot carry incident roles (the service refuses
 * them), so changing to Audit removes every role.
 */
export function setKind(content: Content, kind: "audit" | "incident"): Content {
  return editing(content, (c) => {
    c.kind = kind;
    if (kind === "audit") {
      eachContainer(c, (box) => {
        for (const q of box.questions ?? []) if ("incidentRole" in q) delete (q as { incidentRole?: unknown }).incidentRole;
      });
    }
  });
}

