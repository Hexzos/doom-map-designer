# Doom 3 Dimensional Study — D4

D4 consolidates campaign `MEASURED` evidence after an aggregate D3.1 sanity-review approval. It does not generate DMD presets or Deck semantics. Per-candidate human rates remain unavailable because the browser review JSONL was not exported.

## Evidence overview

| Population | Count | Reliability | Evidence |
|---|---:|---|---|
| Rooms | 868 | HIGH RELIABILITY | HIGH |
| Corridors | 122 | USABLE WITH CAUTION | MEDIUM |
| Door openings | 33 | LOW RELIABILITY | LOW |
| Stairs | 58 | LOW RELIABILITY | LOW |
| Stacked architecture | 293 | HIGH RELIABILITY | HIGH |

## Rooms

Clear-height modes: 160 (147, 24 maps), 128 (94, 25 maps), 192 (70, 20 maps), 256 (59, 23 maps), 144 (41, 11 maps), 384 (30, 11 maps), 168 (22, 10 maps), 184 (20, 11 maps). Median 192; P25/P75 160/280. Mode records retain map coverage so map-local repetition is not mistaken for a global convention.

## Corridors

Width modes: 128 (61, 24 maps), 64 (18, 12 maps), 96 (5, 4 maps), 32 (5, 3 maps), 80 (4, 3 maps), 144 (4, 2 maps), 160 (3, 3 maps), 56 (3, 2 maps). Height modes: 192 (16, 9 maps), 256 (16, 9 maps), 160 (15, 10 maps), 128 (12, 5 maps), 176 (5, 3 maps), 168 (4, 3 maps), 144 (4, 3 maps), 512 (4, 2 maps). Values at or below 32 DU remain questionable special cases rather than baseline evidence.

## Doors

Door geometry and clear openings are separate populations. 263 entities have measurable geometry; only 33 openings were resolved, so opening evidence is weak.

## Steps, stairs, and platforms

Step brush thickness is reported but is not relabeled as navigable rise. Stair rise increments and counts are measured; run, span, and slope remain insufficient because D2 did not preserve them. Platform results remain usable only with caution.

## Structural thickness and grids

Wall thickness modes: 8 (3894, 27 maps), 16 (2342, 27 maps), 32 (1201, 27 maps), 24 (331, 27 maps), 4 (290, 25 maps), 1 (235, 24 maps), 64 (218, 23 maps), 2 (128, 24 maps). Floor thickness modes: 8 (2521, 28 maps), 16 (1001, 27 maps), 32 (463, 27 maps), 4 (127, 22 maps), 24 (100, 22 maps), 64 (82, 19 maps), 2 (45, 16 maps), 56 (31, 7 maps). Ceiling thickness modes: 8 (2521, 28 maps), 16 (1001, 27 maps), 32 (463, 27 maps), 4 (127, 22 maps), 24 (100, 22 maps), 64 (82, 19 maps), 2 (45, 16 maps), 56 (31, 7 maps). Grid alignment is recomputed separately for STRUCTURAL, DETAIL, and TRIM geometry across X/Y/Z; no DMD grid is selected.

## Vertical and stacked architecture

Stacked architecture appears in 23/28 campaign maps with 293 candidates and maximum observed local depth 6. These are `SPATIAL_LAYER`/`STACK_DEPTH` observations, not evidence that Doom 3 uses DMD Decks.

## Patches

38627 campaign patches were confirmed. Dominant control grids: 3×3 (34561, 27 maps), 9×3 (3162, 25 maps), 5×3 (471, 21 maps), 3×5 (141, 14 maps), 5×7 (78, 3 maps), 9×5 (34, 8 maps), 3×11 (31, 3 maps), 7×3 (28, 8 maps). No defaults are inferred.

## Limitations

- D3.1 supplied aggregate approval but no per-record exported states, so confirmation/rejection rates are unavailable.
- Door opening, Step run, Stair run/span/slope, family comparisons, and patch control-point alignment remain insufficient.
- D2 volume bounds approximate spatial occupancy; outliers and low-confidence candidates remain visible.

## D5 boundary

Evidence suitable to inform a future profile: Room clear-height distributions, Corridor width/height distributions, structural wall/floor/ceiling thickness, semantic grid alignment, stacked-architecture prevalence and depth, campaign patch grid frequencies. Insufficient categories: Door clear-opening campaign conventions, Step run and isolated rise, Stair run/span/slope, map-family comparison, patch control-point alignment. D4 generated zero `RECOMMENDED` records and zero Deck semantics.
