# 028. Research

| | |
|---|---|
| Status | Approved by merge (constitution amendment 1) |
| Spec | [spec.md](spec.md) |

Checked on 25-12-2026: versions, licences and dates from the npm registry; sizes measured by bundling each one with esbuild (minified, gzip); project status from its repository on GitHub.

| Library | Licence | Last release | Size | Finding |
|---|---|---|---|---|
| `d3` (all) 7.9.2 | ISC | 11-2026 | 92.5 KB | Over the 30 KB limit for a part loaded on demand. It also changes the page itself, which conflicts with React |
| `d3-hierarchy` 3.1.3 and `d3-shape` 3.2.1 | ISC | 11-2026 | 6.0 KB | Pure calculations: positions and curve paths. React draws the result |
| the same with `d3-zoom` and `d3-selection` | ISC | 11-2026 | 23.5 KB | Fits, but free zoom is not needed in these maps |
| `@jsplumb/browser-ui` 6.2.10 | MIT or GPL-2.0 | 07-2023 | 65.9 KB | No release for over three years. The repository now belongs to VisuallyJs, whose free version carries a watermark and is for evaluation and qualifying non-commercial use |
| `@xyflow/react` (React Flow) 13.1.0 | MIT | 12-2026 | 85.4 KB | Well kept, made for React. Right when people draw their own graph; more than an ordered list of levels needs |

- **R1. What we have to draw.** The workflow record is an ordered list of up to five levels, a condition points at one earlier question, and the hierarchy is a tree. None is a free graph, so none needs an editor for drawing lines.
- **R2. Accessibility.** Boxes drawn in SVG or on a canvas are not buttons. HTML boxes with SVG lines behind them keep the keyboard, focus and text size working.
- **R3. Data for the workflow, logic and hierarchy maps.** It is already on those pages. No service change.
- **R4. Data for "where it is used".** The lists of schedules, group audits, approval workflows and distribution rules exist, but none can be filtered by checklist. `assignee-rules/match` answers for one location and checklist. Each list needs a `checklistId` filter.
- **R5. Impossible conditions.** The builder model already finds conditions that point at a later or missing question; the map can use the same functions.
- **R6. Existing charts.** Our own small chart parts cover the current reports. Replacing them with d3 would add weight and change nothing a person sees.
