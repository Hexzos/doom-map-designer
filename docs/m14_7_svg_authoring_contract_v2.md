# M14.7 — SVG Authoring Contract V2

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.7 is a post-Beta-0.2.0 authoring refinement intended for a later Beta. It
does not modify the published `beta-0.2.0` release and does not begin M15.

## Authoring contract

Architectural areas should be closed SVG rectangles, polygons, or paths. A
closed shape with `fill="none"` remains an area footprint; fill and stroke are
visual style, not geometry. Stroke width never becomes physical wall
Thickness. Legacy fill-color hints remain supported, while explicit DMD
metadata, semantic groups, user overrides, and topology take precedence.

Recommended external-editor setup:

- grid 16, with grid/node/edge snapping enabled;
- visible stroke and `fill="none"`;
- closed Room and Corridor footprints;
- exact shared boundary segments for intended connections;
- no artificial gaps between connected spaces.

This guidance applies to Inkscape, Illustrator, CAD/vector tools, and other
compatible SVG editors; no particular application is required.

```text
┌──────── Room A ────────┐
└──────────┬──┬──────────┘
           │  │ Corridor
┌──────────┴──┴──────────┐
└──────── Room B ────────┘
```

## Boundary states

`EXACT` means a zero-gap coincident segment and is eligible for the existing M9
OpeningCandidate/CSG path. The shared interval—not SVG stroke width—defines
available opening width. A one-point contact is `POINT_TOUCH` and is not
traversable. Overlap remains supported for legacy review workflows. Separate
contacts on one wall remain separate candidates.

Numeric geometry epsilon is `1e-6` DMD units and only handles floating-point
equivalence. The separate authoring micro-gap threshold is 5 mm:

- 0 mm: `EXACT`;
- greater than 0 through 5 mm: `NEAR`, warning only, not connected;
- greater than 5 mm: intentional `DISCONNECTED` design gap.

Physical comparison is enabled only when SVG root physical size plus `viewBox`,
or an explicit import mapping, establishes millimeters per DMD unit. Unknown
scale is never guessed and reports `PHYSICAL_SCALE_REQUIRED` at the domain
boundary. Minimum distance is geometric and supports parallel angled edges.

## Snap Connection

Snap Connection is explicit, deterministic, lock-aware, ID-preserving, and
undoable. It moves the selected editable object to the fixed reference edge,
advances authoring revision, and reanalyzes connections. Import never performs
hidden welding. Undo restores `NEAR`; redo restores `EXACT`. Existing Physical
World geometry is not regenerated: committed source follows unlock → edit →
`PHYSICAL_STALE` → explicit Rebuild Affected. Location membership survives
because semantic IDs do not change.

The SVG Workspace offers Source Styling, Semantic Outline, Semantic Tint, and
Outline + Tint display modes. Semantic tint is editor-only and is never written
back to the external SVG. Coincident owners retain independent selection and
persistent identity.

Reference fixtures are
[`dmd_m14_7_outline_shared_boundaries.svg`](../tests/fixtures/legacy/svg/dmd_m14_7_outline_shared_boundaries.svg)
and [`dmd_m14_7_near_connection_3mm.svg`](../tests/fixtures/legacy/svg/dmd_m14_7_near_connection_3mm.svg).

## Robust Corridor geometry

Unannotated straight corridors are measured with minimum oriented bounds, not
axis-aligned bounds, so equivalent 0°, 45°, 90°, and 135° footprints classify
consistently. Narrow concave corridors use a rotation-invariant path-shape test
based on perimeter, area, and reflex topology. This recognizes supported L and
bent footprints without treating every concave or broad L-shaped room as a
corridor. Explicit metadata and user overrides remain authoritative.

Diagonal connectivity uses real boundary segments and Euclidean minimum
distance. The exact shared interval remains the M9 `OpeningCandidate` source;
there is no replacement opening system. The final backend-safe fixture uses an
L-shaped corridor whose two terminal contacts are axis-aligned, allowing the
existing M9 wall reconstruction to create two physical passage openings.

SVG arc/curve provenance is stored with the semantic object and survives `.dmd`
save/reopen. Rounded-L semantic classification and Assembly intent are
supported. Physical commit is deliberately blocked with
`CURVE_PHYSICAL_APPROXIMATION_UNSUPPORTED` until DMD has an explicit safe curve
approximation; it never silently replaces the rounded corner with unrelated
square geometry.

Dedicated fixtures are
[`dmd_m14_7_diagonal_corridor.svg`](../tests/fixtures/legacy/svg/dmd_m14_7_diagonal_corridor.svg),
[`dmd_m14_7_l_corridor.svg`](../tests/fixtures/legacy/svg/dmd_m14_7_l_corridor.svg), and
[`dmd_m14_7_rounded_l_corridor.svg`](../tests/fixtures/legacy/svg/dmd_m14_7_rounded_l_corridor.svg).
The sole final MAP is generated from
[`dmd_m14_7_svg_v2_corridor_validation.svg`](../tests/fixtures/legacy/svg/dmd_m14_7_svg_v2_corridor_validation.svg).

## Engine validation

The new corridor validation MAP is source-generated with 24 physical brushes,
two M9 opening records, and bounds `(-16, -16, -16)` through
`(656, 464, 144)`. DoomEdit load/save and `dmap` pass. The compile reports 24
world brushes, 3 entities, 78 planes, 0 area portals, 288 input triangles, 272
edge-optimized triangles, and 502 triangles after final T-junction fixing.
Both `.proc` and `.cm` were generated.

Collision passes with 1 model, 140 vertices, 217 edges, 76 polygons, 24
brushes, 32 nodes, and 21 KB total collision memory. There are no leaks,
degenerate-brush errors, or fatal geometry errors. `node without a volume` is
present and recorded as non-fatal because the complete compile succeeds.

Broader viewport navigation/selection is deferred to M14.8. Transform handles
remain M14.9 work, and Express/Manual extrusion presets and vertical composition
remain M14.10 work.
