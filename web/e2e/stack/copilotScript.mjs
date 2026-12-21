// The scripted model's answers for the end to end stack (010 T13), by kind: the copilot service
// reads them from COPILOT_SCRIPT when it starts (services/copilot model.py `from_file`). Nothing in
// the stack calls a real model. The specs import the texts they expect from here.

const answer = (label, score, { failed = false, na = false, colour = "green" } = {}) => ({ label, colour, score, failed, na });
const PASS_FAIL = [answer("Pass", 100), answer("Fail", 0, { failed: true, colour: "red" }), answer("N/A", null, { na: true, colour: "grey" })];
const check = (text) => ({ type: "single-choice", text, help: "", required: true, options: PASS_FAIL, unit: "" });

export const DRAFT_NAME = "Weekly fire safety walk";
export const DRAFT_QUESTION = "Are fire exits clear?";
export const ANSWER_TEXT = "Here are the audit results by location for the last 30 days. The figures are linked below.";
export const INSIGHT_TEXT = "Audit results by location are ready to compare for this period.";

export function copilotScript() {
  return {
    kinds: {
      draft: {
        name: DRAFT_NAME,
        description: "A short walk round the office to check fire safety.",
        scoring: true,
        pages: [
          {
            title: "Walk round",
            sections: [
              { title: "Exits", questions: [check(DRAFT_QUESTION), check("Are exit signs lit?"), check("Are fire doors closed?")] },
              { title: "Alarms", questions: [check("Was the alarm tested this week?"), check("Are call points clear?")] },
            ],
          },
        ],
      },
      insights: {
        observations: [{ text: INSIGHT_TEXT, figures: "Audits by location for the period", source: "audit_results" }],
      },
      chat: [
        {
          toolUse: {
            name: "audit_results",
            input: { groupBy: "location", from: null, to: null, companyIds: [], locationIds: [], checklistIds: [] },
          },
        },
        ANSWER_TEXT,
      ],
    },
  };
}
