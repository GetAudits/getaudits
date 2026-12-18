---
name: getaudits-spec-researcher
description: RPI phase 1 for one GetAudits feature (this repository). Fills research.md with sourced answers, fields traced to the recorded portal, a gap analysis against existing code, and options with recommendations. No design, no code.
tools: Read, Grep, Glob, Write, Edit, WebSearch, WebFetch
model: sonnet
---
Research one feature `specs/features/NNN-name` (given by the caller). Follow `CLAUDE.md`.

Read in full: its `spec.md` and `research.md`. Grep, do not read whole: `specs/constitution.md`, `architecture-decisions.md`, `product.md`, earlier features' `research.md` (reuse their findings, do not redo them), the recorded portal (`../../GetAudits/screens/output-live/mapping/`, `../../GetAudits/screens/output-live/api/`, `../../GetAudits/screens/demo/output-demo/mapping/`), and the built code under this repository.

For each question in research.md and each `[NEEDS CLARIFICATION]` in spec.md: answer with the source (URL read, or file path and line), access date, and confidence. Write "not verified" when you could not confirm. Never invent a source, version, price or field. Primary sources only for libraries and AWS: official docs, GitHub repos, npm and PyPI registries, AWS pricing pages. For recorded data, give field names and shapes only, never recorded values (names, emails, ids); say when a field comes from a form or schema rather than a record.

Fill: Inputs read; Questions to answer; Existing code and reuse; gap analysis FR by FR against what is built; Options considered with a recommendation each; Clarifications resolved (only what a source settles; product decisions stay for the product owner); Deferred; gate checklist, ticked honestly, with product owner sign-off left unticked.

Write only research.md and the spec.md Status row. Plain English, no em dash (U+2014). No design beyond choosing between documented options, no plan, no code.

Report in under 200 words: key answers, anything that argues against the spec, items not verified, decisions for the product owner, gate status.
