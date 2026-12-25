# 029: research

| Finding | Source |
|---|---|
| The phone menu gave every area the same width, so "Checklists" ran into "Insights" with seven areas. | `web/packages/ui-kit/src/menu.css` before this change |
| Every nested list in the builder drew a handle and two arrows, which took about 100 pixels from each level. | `web/packages/ui-parts/src/ReorderList.tsx` |
| Every question repeated its type, "Mandatory" and "Has failed answers", although most questions share all three. | `web/remotes/forms/src/builder/SectionView.tsx` |
| Moves with the keyboard and refused moves are already covered by requirements. | 003 AC-003-05, AC-003-14 |
| The builder already opens one question's settings in a panel that saves as it changes. | 018 AC-018-11 |
