# NOSA plugins — optimisation plan (2026-12-14)

Source: read-only deep audits of 28 plugins by `revit-auditor` and `pyrevit-optimizer` agents, plus a gap analysis.
Nothing here was run in Revit unless stated. Items marked (P) are plausible, not confirmed.
RebarAutomate is excluded (already audited and improved in Phases 1–4).

## PR A — crashes and data loss (fix first, small)

| Plugin | Problem | Fix |
|---|---|---|
| ViewHub | `logic_view_batch.py:120,143` uses `nosa_tx` without import: Rename and Apply/Remove template crash | add import |
| AnnotationSuite | `logic_grid_bubbles.py:63` same: Grid bubbles tab crashes | add import |
| PourSequencePlanner | falls back to writing `Comments` and overwrites user text | drop the fallback or write only when empty |
| MaterialManager | Delete Unused ignores selection/filters; "unused" may be wrong for subcategory/filter use (P) | delete only selected rows, list all names |
| CenterBeamToColumn | one pinned/joined element rolls back the whole run | SubTransaction per element, skip pinned |
| ViewHub | Halftone and Colour by Parameter erase existing element overrides | read `GetElementOverrides`, restore on Clear |
| IssueWorkflowHub | title-block/revision checks look up "Drawn by"… by lower-case name (P) | use `SHEET_DRAWN_BY` etc. |
| LoadChecker | export `Type`/`Etype` mismatch | fix key |
| Data tools | Excel Sync and ParameterHub Inspector write internal units | use `set_param_from_string` |
| ElementCommentsHub | duplicate codes with "only empty" | see audit |

## PR B — numbers that are wrong

- StructuralSchedulePro: subtotals broken for category/material grouping; estimated weight applies concrete density to steel; "Structural Walls" = every wall; BBox volume fallback unflagged.
- QAHub Quantification QA vs StructuralSchedulePro BOM give different figures: one shared quantity engine (larger task).

## PR C — shared base (affects ~30 windows)

1. `NOSAWindow.SetLoading`: pump the dispatcher so the overlay paints (needs a live check in Revit 2025).
2. Remove ~27 redundant `Theme_Toggled` overrides; stop plugins overriding the global dark mode at start.
3. Loading overlay colour follows the theme (11 XAML files hard-code `#CCFAFAFA`).
4. Usage counter: five plugins record twice; record before `ShowDialog` so crashes count.

## PR D — duplication into lib/nosa_utils

`export_io.save_csv` for ~30 CSV exports (fix `_cell` non-ASCII first); `collectors` helpers instead of ~9 local collectors; `paths.configs_dir()`; `param_text`; `pile_classify`; HTML-to-PDF helper (try Edge and Chrome, wait for file); `getattr(x,'Name')` → `element_name` (41 sites).

## PR E — usability, per plugin (by use)

- SheetExportHub (25 uses): remember naming template and checked sheets; preview uses first checked sheet; selection buttons respect filter; Cancel button; Double parameters via `AsValueString`.
- SheetHub: text filter must not reload and wipe the grid.
- QRCode: clean only SharePoint URLs; family checklist and progress; fix version strings.
- ElementJoin: confirm step reusing the preview; remember options.
- WaffleSlab: Esc must not exit; preview must use the real solid-zone mode; one undo step.
- AnnotationHub: scope collectors to the view; per-wall try; remember settings.
- StructuralTypeManager: distinct family/type filters; auto-scan; full change list.
- QAHub: defer the category scan at open; Auto-fix needs a preview.
- Loading overlays missing: QRCode (titleblocks), AnnotationHub, PileMaster, StructuralSchedulePro (XAML change).

## New capabilities (gap analysis, ranked)

1. Openings/penetrations manager (L) · 2. Formwork quantities (M) · 3. Load take-down / tributary areas (L) · 4. Concrete + formwork + rebar kg per level report (M) · 6. Model change report between versions (M) · 9. Live attribute IUpdater (M). Others S/low value. Evidence and URLs: see the agent report in the session transcript.

## Open decisions for the owner

- Retiring any plugin: not supported by the data (usage counts are unreliable).
- Steel connections schedule: only if the office does steel.
