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

## Epics

An epic is the issue for one feature folder, `specs/features/NNN-name/`. It is the parent of everything built for that feature, and its progress bar on the board is the feature's progress.

| | |
|---|---|
| Created | When the spec is started (Feature template), before any story or task. Status Spec. |
| Title | `NNN Feature name`, the same as the folder and the README feature index row |
| Labels | `type:feature`, the current `phase:*`, `module:*` |
| Fields | Work item Feature; Feature `NNN`; Module |
| Body | Links to spec.md, research.md, plan.md, tasks.md with each file's approval status; the Why paragraph; "Depends on" epics; the RPI gate checklist; the epic Definition of Done |
| Sub-issues | Its stories, created when the spec lists them. Tasks are created when the plan is approved and sit under the story they serve, or under the epic when they serve no single story (tooling, shared kit, end-to-end tests). |

How an epic moves:

1. **Spec, Research, Plan.** The epic moves through each column with its phase. Its stories move with it.
2. **Review columns.** At each gate the epic waits in the review column with `gate:needs-review` until the product owner's approval is written into the spec file. Then the gate box in the epic is ticked and the label removed.
3. **Implement.** When the plan is approved, the task issues are created from tasks.md and the epic moves to Implement. Work happens on tasks; stories close as their tasks and acceptance criteria are done.
4. **Done.** The epic closes only when it meets the epic Definition of Done below. An epic with open sub-issues is never closed. Work found late becomes a new task under the epic (with a tasks.md row and an Implementation log entry), not a reason to close early.

Scope changes go through the spec first: change spec.md (and plan.md), get it approved, then add, edit or close the matching issues. An epic that is dropped is closed as "not planned", with the reason in a comment and its spec Status set to Withdrawn.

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
| Implement | Tasks being built, one at a time | It meets its Definition of Done |
| Done | Meets its Definition of Done | |

Feature and story issues move through every column. Task issues are created when the plan is approved and use only Implement and Done (plus Backlog while waiting).

The three review columns are the RPI gates. Nothing moves past a review column without the product owner's approval written in the spec files, not only on the board.

## Definition of Ready

Work may enter Implement only when:

- the epic's spec, research and plan are approved and recorded in the files;
- the task has a row in the approved tasks.md with Files and a "Done when" check;
- nothing it depends on is still open, or the dependency is named in the task and accepted in plan.md.

## Definition of Done

Each level builds on the one below. Nothing is Done on the board until its whole list is true; a reviewer who finds an unticked item moves it back to Implement.

### Task

- [ ] The test was written first, and the task's "Done when" check passes
- [ ] Quality flow clean (CLAUDE.md): `ruff check` and `ruff format --check` for Python; lint for TypeScript
- [ ] Task tests pass, and the full suite of every package it touched passes
- [ ] No guardrail violation: no em dash, no secrets or recorded account data, no `set_config`, no `BYPASSRLS`
- [ ] tasks.md status is `done`; any deviation is in the Implementation log, with plan.md (and spec.md if behaviour changed) updated in the same PR
- [ ] PR reviewed, CI green, merged to `main`; the task issue is closed by the PR

### Story

- [ ] All its task sub-issues are closed
- [ ] Each of its acceptance criteria passes as a named automated test (from plan.md's test plan), or as a recorded manual check where plan.md says the check is AWS-only
- [ ] Shown working to the product owner, in the browser or against the API
- [ ] The story text, spec.md and the code still agree

### Epic (feature)

- [ ] All its stories and tasks are closed
- [ ] Every acceptance criterion in spec.md passes in CI on `main`
- [ ] Full test suites, builds, size budgets and the duplicate-React check are green on `main`
- [ ] Constitution re-checked on the built code: cross-tenant tests for every tenant table, activity log on every change, entitlement enforced on the server
- [ ] AWS-only items are either done by the product owner or listed in tasks.md as Deferred with an owner and a target feature
- [ ] spec.md, plan.md and tasks.md agree with the code; the Implementation log is reviewed
- [ ] README feature index and SUMMARY.md updated; spec.md Status set to `Done` with the date
- [ ] Product owner sign-off recorded in spec.md (Decisions section), then the epic is closed

Done means the work matches its spec and passes its checks. It is not a statement that the product meets any law, standard or certification; those need their own review.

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
