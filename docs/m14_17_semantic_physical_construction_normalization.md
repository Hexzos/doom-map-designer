# M14.17 — Semantic / Physical Construction Normalization

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Architecture

DMD keeps distinct layers: `Authored SVG → Semantic World → Resolved Construction → Physical World`. The Semantic Spatial Resolver decides what should exist; construction services decide how to build it. M14.15 remains the geometry safety layer and does not decide semantic priority.

Room and Corridor are semantic spatial objects, not idTech4 brush primitives. Both normally resolve through the `HOLLOW` strategy into ordinary convex solid brushes with `FLOOR`, `CEILING` and `WALL_*` roles. Their semantic distinction remains authoritative for connections, openings and topology.

A semantic Solid expresses positive construction intent and is not synonymous with one brush. A closed concave Solid may decompose into several convex physical solid brushes. An open Solid is a wall construction path whose thickness and height produce one or more physical brushes tagged `WALL`.

`HOLLOW` is a construction strategy, not a geometry primitive. Floor, Ceiling and Wall are construction roles. Physical groups support selection, ownership, transformation and provenance; they are not low-level geometry types.

## Closed Boundary Authority

Resolved closed Room, Corridor and Solid footprints are authoritative against ordinary open Solid construction. M14.17 operates on construction copies and never changes authored SVG footprints.

The resolver subtracts authoritative resolved footprints from the already offset open-wall profile, making contact thickness-aware. It partitions at Z interval boundaries, so non-overlapping vertical geometry is preserved and partial vertical overlap affects only the actual interval.

- `AUTHORITATIVE_TERMINATION`: an intersecting open wall ends at the closed boundary.
- `OPEN_SOLID_SPLIT`: useful construction survives on both sides.
- `EXACT_TERMINATION`: an endpoint already touches the boundary without extension or repair.
- `REDUNDANT_OVERLAP`: a fully redundant resolved volume is suppressed.
- `OPEN_SOLID_PARTIAL_SUPPRESSION`: only an overlapping interval is removed.

Intentional diagonals use the original resolved polygon; no orthogonalization is introduced. Touching brushes retain separate owners. Additive physical metadata records owner, strategy, geometry type, roles and structured resolution data.

## Explicit exceptions

Authority applies to ordinary open constructive Solid paths. Void remains a non-brush subtractive reservation. Openings, doors and M14.16 explicit CSG may intentionally modify eligible physical walls. Manual overrides remain tracked and prevent silent regeneration. Reference remains non-physical; Negative remains constructive toward negative Z and is not Void.

## Required invariants

### INVARIANT A — SEMANTIC VS PHYSICAL

Room and Corridor are semantic spatial objects, not low-level idTech4 brush types.

Their HOLLOW construction consists of one or more convex physical solid brushes assigned construction roles such as FLOOR, CEILING and WALL.

A semantic Solid likewise produces one or more convex physical solid brushes.

### INVARIANT B — HOLLOW

HOLLOW is a construction strategy, not a physical brush primitive.

It constructs a shell using physical solid brushes.

### INVARIANT C — CLOSED BOUNDARY AUTHORITY

Walls derived from resolved closed semantic footprints preserve their structural boundary when intersected by ordinary Open Solid construction.

The Open Solid construction terminates, splits or suppresses only the intersecting/redundant portion.

The closed-derived wall is not cut merely because the Open Solid intersects it.

### INVARIANT D — EXPLICIT INTENT OVERRIDES NORMAL PRIORITY

Void, explicit CSG subtraction, openings and other explicitly subtractive operations may intentionally modify an authoritative boundary.

### INVARIANT E — SOURCE PRESERVATION

Spatial resolution modifies resolved construction and Physical World output, not the authored SVG source.

## Compatibility

No persisted semantic names or physical object kinds were renamed. Existing `.dmd` data remains valid; M14.17 metadata is additive. Existing `semantic_object_id`, `brush_roles`, group selection, ungrouping and physical override contracts are preserved.

## Validation fixture

`[historical local artifact; not distributed]` is generated through `PhysicalCommitService` and the official Doom 3 MAP exporter. Its JSON report checks source preservation, ownership, roles, convexity, positive volume and MAP syntax. DoomEdit loaded and saved the fixture; `dmap` processed 28 world brushes, generated `.proc` and `.cm`, and reported no leak, degenerate brush or fatal geometry error.

## Known limitations

- DoomEdit's load summary displayed `0 brushes / 1 entities`, although its saved MAP was immediately read by `dmap` as 28 world brushes. This is retained as a non-blocking editor-counter observation.
- DoomEdit emitted a non-blocking `_emptyname` image warning; `_emptyname` is not present in the serialized fixture.
- Partial-Z resolved intervals are physical construction data, not editable Semantic World children.
- Curves use their approved sampled boundary and do not invent missing curve intent.
- Ambiguous near contacts outside configured tolerances remain unchanged instead of being guessed or extended.
