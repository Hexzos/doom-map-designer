# Doom 3 Dimensional Study — D5 Profile Synthesis

D5 converts reviewed evidence into a research profile at `profiles/doom3_dimensions.json`. It is not loaded by the runtime and does not modify M7.7 or geometry generation.

## Confidence structure

- **High:** grid snapping, structural 8/16 task profile, convex brushes, opaque sealing, patch/brush separation, 3x3 patch starting convention, controlled non-overlapping Hollow shells.
- **Medium/contextual:** Room and Corridor dimensional families, 8/16/32 thickness families, stacked-architecture representation requirements.
- **Insufficient/review:** Door clear openings, Step/Stair presets, and gameplay clearance.

## Task-aware grid

Structural/world-sealing work is centered on 8/16 DU. Finer grids remain allowed but warn for structural work. Detail, trim, fine, and corrective tasks receive guidance rather than unsupported numerical defaults.

## Hollow and sealing

Generated shells should use convex, opaque, snapped, non-overlapping pieces with clean touching boundaries and micro-gap diagnostics. Curved visual patches require structural brush proxies where sealing is needed.

## Dimensional families

Room clear-height candidates: 160, 128, 192, 256, 144 DU. Corridor width candidates: 128, 64, 96, 144 DU; 32 DU is excluded from stable choices. Corridor height candidates: 192, 256, 160, 128, 168 DU. These retain measured variability and are not canonical standards.

## Blocked categories

No stable Door opening, Step/Stair, or gameplay-clearance preset is generated. Those categories require stronger or canonical evidence.

## SVG → Hollow

`SVG boundary → scale normalization → structural profile → grid-aware Hollow → brush validation → leak-safe MAP`. Orthogonal anchors favor structural compatibility; curve points are not destructively snapped wholesale.
