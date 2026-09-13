# id Tech 4 Patches and Hybrid Curved Architecture

## Patch foundation

`PatchSurface` is a generic DMD geometry type independent of SVG. It stores a named material, an explicit row/column grid of `PatchControlPoint(x, y, z, s, t)` values, optional subdivisions, structural role, and source provenance. Grids must have consistent odd dimensions of at least 3×3 and remain within configured row, column, and total-control-point limits. Bounds and finite translate/rotate/scale/mirror transformations are available without reproducing renderer tessellation.

`Doom3MapExporter` writes these surfaces as `patchDef2` primitives while leaving existing `brushDef3` output unchanged. Patches have visual, decorative, or structural-proxy-companion roles. They are never classified as sealing-required and carry no collision or sealing assumption.

`ParametricCurvePatchAdapter` maps an `ArcSegment` or quadratic/cubic `BezierSegment` directly to a compact quadratic control guide, then spans that guide vertically between `bottom_z` and `top_z`. The parametric curve remains authoritative; the adapter does not flatten through the structural M7.3 tessellator first.

## Hybrid architecture

Hybrid output has one shared logical source with two consumers:

```text
Parametric Arc/Bézier
    +-- adaptive linearization -> structural brush wall group
    +-- curve patch adapter    -> smooth visual PatchSurface
```

`BRUSH_ONLY` retains established M7.4/M7.5 behavior. `HYBRID` adds optional visual companions while Floors, Ceilings, Corridor caps, sealing, and collision remain brush-based. `PATCH_ONLY_VISUAL` is rejected for structural Room and Corridor walls.

Each `StructuralProxyRelationship` records the owning Room/Corridor, BoundaryPath, source segment, structural wall indices, visual patch, and Corridor side where applicable. A centralized visual offset avoids coincident surfaces and is checked against an alignment tolerance. Structural and visual resolution remain conceptually separate.

Structural generation runs first and is blocking. Optional patch failure produces `PATCH_GENERATION_FAILED` and falls back to a valid brush-only result. Patch success can never mask structural failure. Re-running hybrid generation after a source edit regenerates both products from the same authoritative curve.

M7.6/M7.7 do not provide patch-based sealing, patch Floors/Ceilings, openings, custom collision, terrain, full patch editing, vertical Corridors, Deck behavior, or GUI tools.
