# DOOM 3 DIMENSIONAL STUDY — D4.1
## ORIGINAL GAME vs COMMUNITY CROSS-VALIDATION

D4 remains the primary empirical baseline. This stage compares it with 12 external sources and generates no DMD recommendations. The Dark Mod evidence is classified as idTech4 geometry practice, not Doom 3 gameplay scale.

## Summary matrix

| D4 finding | Original game evidence | Community evidence | Relationship | Confidence effect | D5 status |
|---|---|---|---|---|---|
| GRID | Structural coordinates: ~93% aligned at 8 DU and ~78% at 16 DU | Editor documentation requires snapped primitives; examples use 16, 8, and 4 depending on task. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| ROOMS | Room height modes 160/128/192/256/144 | Explicit external dimensional evidence is sparse; a curved-hall tutorial uses 128-DU walls and room tools derive thickness from current grid. | CONTEXT_ONLY | UNCHANGED | SAFE_TO_INFORM_D5 |
| CORRIDORS | Width mode 128; height modes 192/256/160/128 | Curved-hall workflow uses brush-to-3x3 patches, grid 16, and a 128-DU wall but does not establish universal corridor clearance. | PARTIALLY_SUPPORTS | UNCHANGED | SAFE_TO_INFORM_D5 |
| DOORS | 263 geometry samples, 33 resolved openings | Task-specific documentation uses grid 8 for frames, but no broad Doom 3 clear-opening standard was established. | CONTEXT_ONLY | UNCHANGED | INSUFFICIENT_FOR_D5 |
| STEPS_STAIRS | Rise candidates include 8/16/24/32 plus suspect large increments | Brushes commonly create steps, but reliable Doom 3 rise/run conventions were not found in the selected sources. | INSUFFICIENT_EVIDENCE | WEAKEN | REQUIRES_REVIEW |
| STRUCTURAL_THICKNESS | Wall/floor/ceiling modes strongly include 8/16/32 | Create Room/Hollow wall thickness follows current grid, and structural examples use grids 8/16; this explains recurrence but does not prove thickness standards. | SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| BRUSH_CONSTRUCTION | D2 separates structural world brushes from detail/trim | DarkRadiant defines convex brushes for coarse walls/floors/ceilings and suggests func_static for fine detail. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| CONVEXITY | DMD/D4 assumes convex physical brushes | Editor documentation explicitly states every brush must be convex and L/U forms need multiple brushes. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| CSG_HOLLOW | DMD favors controlled shell pieces | DarkRadiant describes Hollow as legacy/inferior to Create Room because walls overlap and complex input increases complexity; DoomEdit documents manual six-brush rooms and subtraction. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| LEAKS_SEALING | D4 separates structural/sealing geometry | Multiple docs require opaque brush shells, grid discipline, and warn tiny gaps or external entity origins can leak. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| PATCHES | 3x3 overwhelmingly dominant; 9x3 next | A Doom 3 curved-hall tutorial uses four default 3x3 patches; documentation separates control grids from render subdivision. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| PATCH_SEALING | D4 keeps patches separate from structural thickness | Editor and community documentation explicitly state patches are one-sided visual surfaces and cannot seal the void without brushes. | STRONGLY_SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| CURVED_ARCHITECTURE | Patch populations are large and separate | Historical Doom 3 practice constructs curved floors, walls, and ceilings from aligned patches, with a structural hull still required at map boundaries. | SUPPORTS | STRENGTHEN | SAFE_TO_INFORM_D5 |
| VERTICAL_ARCHITECTURE | Recurring local Z planes and clear heights | Editors support arbitrary overlapping/stacked primitives and multi-axis views, but sources do not define a universal vertical module. | CONTEXT_ONLY | UNCHANGED | SAFE_TO_INFORM_D5 |
| STACKED_ARCHITECTURE | 293 candidates across 23/28 maps; depth up to 6 | idTech4 additive solid construction permits independent spaces at different Z; external sources offer conceptual support but no comparable population statistic. | CONTEXT_ONLY | UNCHANGED | USE_WITH_CAUTION |
| UNITS_TEXTURES | D4 dimensions are Doom units | Documentation treats units as editor/game units; one tutorial pairs a 128-DU wall with a 128-pixel texture for convenience, not a universal conversion. | CONTEXT_ONLY | UNCHANGED | USE_WITH_CAUTION |
| GAMEPLAY_CLEARANCE | Door openings and Step/Stair evidence are weak | Original source/CVar docs identify the authoritative systems, but this pass did not validate complete collision, step, and clearance values. | INSUFFICIENT_EVIDENCE | UNCHANGED | INSUFFICIENT_FOR_D5 |

## GRID

Original structural geometry is about 93% aligned at 8 DU and 78% at 16 DU. External material consistently requires grid-snapped primitives but demonstrates different grids by task: 16 for a curved corridor, 8 for door-frame work, and 4 in a simple-room tutorial. This strengthens grid discipline while contradicting any single universal grid interpretation.

## ROOMS / CORRIDORS / DOORS

External sources support brush-shell construction and provide isolated 128-DU/tutorial examples, but they do not independently establish population-wide Room, Corridor, or clear-opening dimensions. D4 Room/Corridor measurements remain primary. Door openings remain insufficient for D5.

## STEPS / STAIRS

No selected source establishes a robust Doom 3 rise/run convention. D4's large inferred rise increments remain a medium-severity review issue; 8/16/24/32 observations are not presets.

## STRUCTURAL / CSG

Editor documentation strongly supports convex physical brushes, separate fine-detail entities, opaque brush sealing, and controlled room shells. DarkRadiant describes legacy Hollow as inferior to Create Room because its corner brushes overlap and complex shapes increase fragmentation.

## PATCHES / CURVES

The measured dominance of 3x3 patches is strongly supported by the historical curved-hall tutorial. Control grids, editor grids, and render subdivisions remain distinct concepts. Curved visual patches require structural brush sealing at map boundaries.

## LEAKS / SEALING

Multiple sources support snapped opaque brush shells and warn that tiny gaps and misplaced entity origins can cause leaks. This strengthens D4's brush/patch and structural/detail separation.

## VERTICAL / STACKED ARCHITECTURE

External practice is conceptually compatible with multiple local spaces at different Z, but supplies no comparable stack-population statistics. Stack prevalence remains usable with caution; the dominant 8-DU vertical gap may also encode slab thickness. No Deck semantics are attributed to Doom 3.

## GAMEPLAY CLEARANCE

The original GPL source and SDK CVar documentation are the correct authorities, but this pass did not establish a complete validated collision/step/door-clearance dataset. Gameplay clearance remains insufficient for D5.

## ANNEX — GRID SCALE BY AUTHORING TASK

| Task | Measured Doom 3 grid behavior | Community practice | Agreement | Risk | D5 implication |
|---|---|---|---|---|---|
| MACRO_LAYOUT | 32–256 available; D4 rooms include large footprints | Coarse grids and 1024-unit editor blocks support blockout context | PARTIALLY_SUPPORTED | LOW | USE_WITH_CAUTION |
| STRUCTURAL_BLOCK | STRUCTURAL: 93% at 8, 78% at 16 | Snapped brushes; examples use 8/16 for structural work | STRONGLY_SUPPORTED | LOW | SAFE_TO_INFORM_D5 |
| WORLD_SEALING | SEALING alignment measured separately | Opaque snapped brush shells; small gaps increase leak risk | SUPPORTED | HIGH | SAFE_TO_INFORM_D5 |
| ROOM_CORRIDOR | Room/corridor modes favor multiples of 8/16 | Tutorials demonstrate grids 4 and 16 depending on construction | PARTIALLY_SUPPORTED | MEDIUM | USE_WITH_CAUTION |
| DOOR_OPENING | DOOR brush alignment measured separately | One TDM tutorial uses grid 8 for frames | PARTIALLY_SUPPORTED | MEDIUM | USE_WITH_CAUTION |
| STAIRS_STEPS | STEP alignment measured; semantics remain weak | Grid/brush practice applies, but explicit rise/run consensus absent | NOT_DEMONSTRATED | HIGH | REQUIRES_REVIEW |
| SIMPLE_DETAIL | DETAIL alignment remains high at small grids | Documentation favors func_static for fine detail; no universal grid | PARTIALLY_SUPPORTED | MEDIUM | USE_WITH_CAUTION |
| TRIM | TRIM alignment measured separately | Task-specific fine-grid practice is plausible but sparsely explicit | PARTIALLY_SUPPORTED | MEDIUM | USE_WITH_CAUTION |
| FINE_DETAIL | 1–4 DU alignment available in measured detail/trim | Grid 4 room example and sub-unit editor availability provide context | PARTIALLY_SUPPORTED | MEDIUM | USE_WITH_CAUTION |
| PATCH_MANIPULATION | Patch control-point coordinates unavailable; 3x3 control grids dominate | Grid snap applies to patch points; control grid differs from editor grid/subdivision | SUPPORTED | HIGH | SAFE_TO_INFORM_D5 |
| VERTEX_CORRECTION | No operation-history evidence in maps | Docs require snapped primitives; sub-unit grids exist for precision | CONTEXT_ONLY | HIGH | USE_WITH_CAUTION |

The coarse-to-fine task hierarchy is partially supported. The strongest evidence is for grid snapping and structural safety, not fixed per-task numerical presets.

GRID TASK HYPOTHESIS SUPPORTED: PARTIAL

DMD grid presets generated: 0

DMD grid behavior implemented: NO

## Possible D4 issues

- MEDIUM: Stair grouping may join unrelated elevations.
- MEDIUM: 8-DU stack gaps may partly reflect separating slabs.
- LOW: External sources do not independently validate every inferred interior bound.

Original D4 modified: NO. DMD recommendations: 0. DMD Deck semantics: 0.
