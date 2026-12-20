import type { ReportSettings, ReportSettingsIn } from "../api/generated/reports/types.gen";

export type Part = NonNullable<ReportSettings["parts"]>[number];
export type Placement = "left" | "centre" | "right";

/** FR-006-25's parts in their default order, with the names the settings screen shows. */
export const PARTS: { key: Part; label: string }[] = [
  { key: "header", label: "Header" },
  { key: "history", label: "Score history" },
  { key: "summary", label: "Summary" },
  { key: "sections", label: "Score by section" },
  { key: "failed", label: "Failed answers" },
  { key: "answers", label: "Answers" },
  { key: "actions", label: "Actions" },
  { key: "setup", label: "Setup" },
  { key: "confidentiality", label: "Confidentiality text" },
];
export const PART_LABEL: Record<Part, string> = Object.fromEntries(PARTS.map((p) => [p.key, p.label])) as Record<Part, string>;

export const TITLE_MAX = 120;
export const TEXT_MAX = 2000;

/** The form's state: every part with whether it is shown, in the chosen order. */
export type Draft = {
  title: string;
  parts: { key: Part; shown: boolean }[];
  description: { enabled: boolean; text: string };
  confidentiality: { enabled: boolean; text: string };
  primary: { logoId: string; placement: Placement } | null;
  secondary: { logoId: string; placement: Placement } | null;
};

export function draftOf(s: ReportSettings): Draft {
  const chosen = s.parts ?? PARTS.map((p) => p.key);
  const hidden = PARTS.map((p) => p.key).filter((k) => !chosen.includes(k));
  const logo = (l: { logoId: string; placement?: Placement } | null | undefined) =>
    l ? { logoId: l.logoId, placement: l.placement ?? "left" } : null;
  return {
    title: s.title ?? "Audit report",
    parts: [...chosen.map((key) => ({ key, shown: true })), ...hidden.map((key) => ({ key, shown: false }))],
    description: { enabled: s.description?.enabled ?? false, text: s.description?.text ?? "" },
    confidentiality: { enabled: s.confidentiality?.enabled ?? false, text: s.confidentiality?.text ?? "" },
    primary: logo(s.logos?.primary),
    secondary: logo(s.logos?.secondary),
  };
}

export function inputOf(d: Draft): ReportSettingsIn {
  return {
    title: d.title.trim(),
    parts: d.parts.filter((p) => p.shown).map((p) => p.key),
    description: d.description,
    confidentiality: d.confidentiality,
    logos: { primary: d.primary, secondary: d.secondary },
  };
}

/** Problems the server would refuse, so the form can say so before sending. */
export function problemsOf(d: Draft): Record<string, string> {
  const out: Record<string, string> = {};
  const title = d.title.trim();
  if (!title) out.title = "Enter a title.";
  else if (title.length > TITLE_MAX) out.title = `Use at most ${TITLE_MAX} characters.`;
  if (!d.parts.some((p) => p.shown)) out.parts = "Show at least one part.";
  if (d.description.text.length > TEXT_MAX) out.description = `Use at most ${TEXT_MAX} characters.`;
  if (d.confidentiality.text.length > TEXT_MAX) out.confidentiality = `Use at most ${TEXT_MAX} characters.`;
  if (d.confidentiality.enabled && !d.confidentiality.text.trim()) out.confidentiality = "Enter the text, or turn it off.";
  if (d.description.enabled && !d.description.text.trim()) out.description = "Enter the text, or turn it off.";
  return out;
}
