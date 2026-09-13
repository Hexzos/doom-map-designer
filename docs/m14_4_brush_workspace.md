# M14.4 — Brush Workspace and Physical Editing Foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

The Brush Workspace treats committed Physical World geometry as authoritative. Physical
edits never write backward into SVG semantics and never trigger automatic regeneration.

## Geometry and views

The workspace renders actual convex plane-solid intersections in TOP, FRONT, SIDE, and
PERSPECTIVE projections with flat or wireframe presentation. Shared selection synchronizes
the viewport, Project Tree physical groups, and the Inspector. OBJECT, FACE, EDGE, and
VERTEX are distinct physical modes; they do not reuse SVG Node Mode.

Object Move, Z Rotation, and positive Scale transform plane equations deterministically.
Face Push/Pull moves one plane along its normal. Edge editing is deliberately limited to
moving the two incident planes of a simple convex edge. Vertex editing moves the three
incident planes of a simple trihedral vertex. This restriction keeps Doom brush planes
authoritative and avoids fake mesh edits. The candidate intersection must remain finite,
closed, convex, face-bounded, and non-zero-volume or the command is rejected without
mutation. Grid values remain 256 through 1; the GUI command boundary supplies snapped
values and commits once per completed operation.

## Provenance and divergence

Generated groups begin as `GENERATED_PHYSICAL`. Direct modification transitions the owner
to `GENERATED_MODIFIED`, preserves semantic/source/rebuild-unit provenance and the original
generation state, and records `physical_manual_divergence`. It does not increment semantic
authoring revision or pretend regeneration occurred. A later M14.3 rebuild of that semantic
scope reports a conflict and cannot silently overwrite the group.

Manual Blocks and duplicates use `MANUAL_PHYSICAL`; duplicates retain `duplicated_from` but
have no fake semantic owner. Physical lock/hide state is independent of SVG authoring lock.
Deleting generated structure records divergence and leak risk; Undo restores exact state.

## Persistence and checkpoint policy

Brush planes, materials, physical IDs, per-brush IDs, provenance, divergence, locks, and
semantic ownership use existing DMD v1 fields and round-trip deterministically. Location
Zones remain semantic and are not changed by physical editing. Export reads Physical World
exactly as edited and does not regenerate from SVG.

Checkpoint A covers rendering, selection, Object transforms, provenance, Undo, and unrelated
fingerprints. Checkpoint B covers component modes, candidate safety, convexity, and leak-risk
feedback. Only the final checkpoint produces a MAP. `_emptyname` remains the accepted
placeholder until the materials milestone; no material browser, lighting, procedural
structures, or Brush topology generators were introduced.

## Final engine checkpoint

The developer opened and saved the final MAP in DoomEdit, then ran `dmap` successfully.
The engine processed 27 world brushes, 3 entities, 114 planes, no areaportals, and bounds
`(-16, -16, -24)` to `(704, 384, 432)`. BSP optimization reported 332 input triangles,
296 after edge removal, and 414 after final T-junction repair. Both `.proc` and `.cm` were
generated. Collision loaded in 11 ms with 1 model, 126 vertices, 235 edges, 92 polygons,
27 brushes, 56 nodes, and 24 KB reported memory.

No leak, degenerate-brush error, invalid plane, or fatal geometry error was reported. The
known `node without a volume` warning was followed by successful BSP/output/collision and
is classified as non-fatal for this checkpoint. No `_emptyname` warning appeared in the
returned log. AAS remained unnecessary because the map contains no relevant actors.
