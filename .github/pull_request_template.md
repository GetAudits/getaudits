## What

Feature: `specs/features/NNN-name`
Phase: Spec / Research / Plan / Implement
Tasks: T…
Closes #   (the task or story; every commit also names it, for example `001 T7: RLS tests (#13)`)

## Gate checklist

Spec or research or plan PR:
- [ ] Every `[NEEDS CLARIFICATION]` is resolved or listed as deferred
- [ ] Product owner approval recorded in the file (Status row or decisions table)
- [ ] Handbook (GetAudits/getaudits-handbook) updated if this adds a feature or changes how we work

Implement PR:
- [ ] Only tasks from the approved tasks.md; deviations logged in the Implementation log
- [ ] Plan and spec updated in this PR if behaviour changed
- [ ] `uv run ruff check .` and `uv run ruff format --check .` clean; `pnpm -r lint` clean
- [ ] Tests pass for each task; full suites pass
- [ ] No secrets, no recorded account data, no em dashes
- [ ] No `Co-authored-by:` or tool attribution lines in commits, this description, or the squash merge message
