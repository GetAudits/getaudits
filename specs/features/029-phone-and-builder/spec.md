# 029: GetAudits on a phone, and the checklist builder

| Field | Value |
|---|---|
| Status | Approved by merge |
| Board | Feature #704, story #705, tasks #706, #707, #708 |
| Depends on | 003, 014, 018, 019, 023, 027 |

## Why

The product owner found menu labels running into each other on a phone, asked for screens made for
a phone rather than shrunk to one, and asked for the checklist builder to be designed again for the
web and for phones.

## Story

**US-029-01.** As someone on site I find, read and finish my work on a phone without zooming,
scrolling sideways or reading words that run into each other. As a checklist author I read and edit
a checklist as one clean document, on a desk or in my hand.

## Requirements

| Id | Requirement |
|---|---|
| FR-029-01 | No words overlap and no page scrolls sideways at 320 pixels and wider. A browser test checks every screen. |
| FR-029-02 | A phone has its own text sizes and shorter labels. Fields stay at 1rem so the phone never zooms in. |
| FR-029-03 | On a phone a table row is a card, sorting is a list, a row's menu and a short question open from the bottom edge. |
| FR-029-04 | An audit in progress shows what is left, the next open question and Submit in one bar in reach of a thumb. |
| FR-029-05 | The builder shows a page as a list of numbered question rows under section headings, with no box inside a box. |
| FR-029-06 | A row shows the question, its answers and only what is unusual: optional, off, a condition, a picture, tags and what a failed answer starts. A failed answer is marked by shape as well as colour and in words for a screen reader. |
| FR-029-07 | Selecting a row opens its settings beside the list, or over it below 64rem, with Previous and Next. |
| FR-029-08 | Each page, section and question has one menu. It holds rename, move, duplicate, select and remove. Dragging and the arrow keys on the handle still work. |
| FR-029-09 | The outline lists pages and their sections, moves to the one selected and marks the one in view. |
| FR-029-10 | The checklist's own settings are a tab of their own. |
| FR-029-11 | On a phone the outline is a sheet opened from a bar that names the section in view, and Add question stays above the areas. |
| FR-029-12 | A reader without the edit permission sees the same document and no edit control. |

## Acceptance

| Id | Check |
|---|---|
| AC-029-01 | The browser test for every screen fails when two words overlap or a page scrolls sideways. |
| AC-029-02 | A question can be opened, changed, moved and removed with the keyboard only, and focus stays with it. |
| AC-029-03 | The builder has no accessibility violation in light and dark at phone, tablet and desktop widths. |

## Out of scope

The map of question logic (028) gets its own tab in the builder when it is built.
