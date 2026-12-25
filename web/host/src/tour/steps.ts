/** One stop of a tour: the part of the screen it points at, and what that part is for. */
export type Step = { target: HTMLElement; title: string; text: string };

/** `[selector, title, text]`: the stop is left out when the screen does not have the part. */
type Written = [selector: string, title: string, text: string | ((part: HTMLElement) => string)];

/** At most this many stops, so a tour takes less than a minute. */
export const MAX_STEPS = 8;

/** The frame round every screen, shown once, on the first screen a person ever opens. */
const FRAME: Written[] = [
  [".ga-menu__areas", "The menu", "Everything is in a few areas. Choose one to see its pages."],
  [".ga-goto", "Search or go to", "Type the name of any screen to open it. Ctrl and K together open it from the keyboard."],
  [".ga-company-switcher", "Company", "You see one company at a time. Change it here."],
  [".ga-header [aria-label='Account'], .ga-header .ga-avatar", "Your account", "Your settings, help, sign out, and this tour whenever you want it again."],
];

/** Screens whose parts need words of their own. The key is the address without record ids. */
const WRITTEN: Record<string, Written[]> = {
  "/audits/start": [["form", "Start here", "Choose the place and the checklist. If one is missing from the list, you can add it without leaving."]],
  "/forms/builder/:id": [
    ["[role=tablist]", "Three views of a checklist", "Questions is where you write it. Logic shows which answers bring up which question. Settings holds scoring and the rest."],
    [".ga-builder__outline", "Outline", "Every page and section. Choose one to go to it."],
    [".ga-builder__question", "A question", "Choose a question to change its text, its answers and what happens when it fails."],
    [".ga-builder__bar button", "Publish", "Changes are saved as you type, and nobody sees them until you publish."],
  ],
};

const shown = (el: HTMLElement) => {
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
};

const words = (el: Element | null | undefined) => el?.textContent?.trim().replace(/\s+/g, " ") ?? "";

/** What the controls of a part are called, as the person reads them. */
const names = (part: HTMLElement, selector: string) => [...new Set([...part.querySelectorAll<HTMLElement>(selector)].filter(shown).map(words))].filter(Boolean).slice(0, 5).join(", ");

/** Parts most screens share. Read from the screen itself, so a new screen has a tour without writing one. */
const SHARED: Written[] = [
  [".ga-page-header__actions", "What you can do here", (part) => `The main actions of this screen: ${names(part, "button, a")}.`],
  ["[role=tablist]", "Views", (part) => `Each one shows another part of this screen: ${names(part, "[role=tab]")}.`],
  [".ga-filter-bar", "Find what you need", "Search, or narrow the list with the filters. What you choose stays shown, so you can take it off again."],
  [".ga-switch--icons", "List or grid", "Show the same records as rows or as cards. Your choice is remembered."],
  [".ga-table, .ga-grid", "The records", "Open one to see all of it. Choose a column heading to sort by it, and the menu at the end of a row for more."],
  [".ga-pagination", "Pages", "Go to the next page, or show more rows at once."],
];

function find(root: ParentNode, selector: string): HTMLElement | undefined {
  return [...root.querySelectorAll<HTMLElement>(selector)].find(shown);
}

function pick(root: ParentNode, written: Written[]): Step[] {
  return written.flatMap(([selector, title, text]) => {
    const target = find(root, selector);
    return target ? [{ target, title, text: typeof text === "string" ? text : text(target) }] : [];
  });
}

/** The named sections of a screen: a settings group, or a part with its own heading. */
function sections(main: HTMLElement): Step[] {
  const out: Step[] = [];
  for (const el of main.querySelectorAll<HTMLElement>("fieldset.ga-setting, section, .ga-card")) {
    // A section inside one that already has a stop is part of it.
    if (!shown(el) || out.some((s) => s.target.contains(el)) || el.querySelector("h1")) continue;
    const title = words(el.querySelector(":scope > legend, h2, h3"));
    if (!title) continue;
    const help = words(el.querySelector(".ga-setting__help, .ga-hint, h2 + p, h3 + p"));
    out.push({ target: el, title, text: help && help.length <= 220 ? help : `This part of the screen is about ${title.charAt(0).toLowerCase()}${title.slice(1)}.` });
  }
  return out;
}

/** The stops for the screen that is open, from top to bottom. */
export function stepsFor(screen: string, welcome: boolean, doc: Document = document): Step[] {
  const main = doc.getElementById("ga-main");
  if (!main) return [];
  const heading = find(main, "h1");
  const about = words(main.querySelector(".ga-page-header__description"));
  const first: Step[] = heading ? [{ target: (heading.closest<HTMLElement>(".ga-page-header") ?? heading), title: words(heading), text: about || "This is where you are. The next stops show its parts." }] : [];
  const own = WRITTEN[screen] ? pick(main, WRITTEN[screen]) : [];
  const rest = own.length ? own : [...pick(main, SHARED), ...sections(main)];
  rest.sort((a, b) => (a.target.compareDocumentPosition(b.target) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
  const frame = welcome ? pick(doc, FRAME) : [];
  return [...frame, ...first, ...rest.slice(0, MAX_STEPS - first.length)];
}
