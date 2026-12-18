# SDD + RPI workflow and board

How a GetAudits story goes from an idea to merged code. The files in `specs/` are the source of truth; the board shows where each piece of work is.

Board: [GetAudits delivery](https://github.com/orgs/GetAudits/projects/1). Use the Board layout grouped by Status; add a second view grouped by Parent issue to see each feature with its stories and tasks.

## Three kinds of issue

| Issue | Template | One per | Holds |
|---|---|---|---|
| Feature (epic) | Feature | `specs/features/NNN-name/` | Links to spec, research, plan and tasks; its stories and tasks as sub-issues |
| Story | Story | user story `US-NNN-xx` in spec.md | The story, its FRs and ACs, which phase it is in |
| Task | Task | task `Tn` in tasks.md | Files, "Done when" check, the story it serves |

Issues point at the spec files; they never replace them. If an issue and a spec disagree, the spec wins and the issue is corrected.

## Board columns (Status)

| Status | Meaning | Leaves when |
|---|---|---|
| Backlog | Idea or request, no spec yet | Someone starts the spec |
| Spec | `spec.md` being written | Spec PR opened |
| Spec review | Product owner reviewing the spec | Approved, Status row says so |
| Research | `research.md` being filled | Research PR opened |
| Research review | Product owner reviewing research and deciding open questions | Approved, decisions recorded in research.md |
| Plan | `plan.md` and `tasks.md` being written | Plan PR opened |
| Plan review | Product owner reviewing the plan | Approved, assumptions marked Decided |
| Implement | Tasks being built, one at a time | All tasks done, all ACs pass |
| Done | Merged; spec, plan and code agree | |

Feature and story issues move through every column. Task issues are created when the plan is approved and use only Implement and Done (plus Backlog while waiting).

The three review columns are the RPI gates. Nothing moves past a review column without the product owner's approval written in the spec files, not only on the board.

## Other fields

| Field | Values |
|---|---|
| Work item | Feature, Story, Task, Spike (GitHub reserves the name "Type") |
| Feature | `001`, `002`, ... |
| Module | configuration, forms, audits, reports, schedules, actions, notifications, host, platform-wide |

The phase is the Status column; the `phase:*` labels mirror it for filtering outside the board.

## Labels

`type:feature`, `type:story`, `type:task`, `type:spike`; `phase:spec`, `phase:research`, `phase:plan`, `phase:implement`; `gate:needs-review`; `module:<name>`; `blocked`.

## Pull requests

One PR per phase output (spec, research, plan) and one per task or small group of tasks. The PR template asks which feature, phase and task it covers, and has the checklist each gate needs. CI runs ruff, tests, builds, size and duplicate-React checks, and the guardrail scan (feature 001, tasks T1 and T23).

## Agents

Claude agents do the work of each phase (see [CLAUDE.md](../CLAUDE.md)): `getaudits-spec-writer`, `getaudits-spec-researcher`, `getaudits-spec-planner`, `getaudits-spec-implementer`. Each phase starts from the written files, not from an earlier chat.

## The book

This repository is published as a GitBook through GitBook's GitHub Sync. [SUMMARY.md](../SUMMARY.md) is the table of contents; it links the spec files directly, so the book is always the current spec. When a feature is added, add its four files to SUMMARY.md in the same PR.
