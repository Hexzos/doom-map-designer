# M14.1 controlled SVG geometry editing

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Purpose and limits

M14.1 makes the SVG workspace a lightweight architectural vector authoring
surface. It supports correcting floorplans, resizing spaces, moving walls and
vertices, simple shape creation, mirroring, alignment, chamfers, and controlled
corner-radius intent. It is deliberately not an illustration editor: there are
no typography, gradients, filters, masks, freehand tools, artistic Bézier
handles, or general Inkscape/Illustrator workflows.

The workspace edits level-layout geometry only. BRUSH, production CSG,
lighting, materials, 3D detail generators, procedural layout systems, and
Location Zones remain outside this milestone.

## External source and authoritative DMD geometry

External SVG files remain immutable provenance. Import creates normalized
semantic footprints in `.dmd`; M14.1 edits those footprints and never writes
back to the source file. The persistent object keeps its source record and
source object ID, while its properties record the original normalized geometry
identity, DMD-modified state, operation, and lightweight geometry revision.

Inspector distinguishes:

- imported, unchanged geometry;
- imported geometry modified in DMD;
- native DMD-authored geometry with no fabricated SVG source ID.

Explicit semantic type, Deck, construction, architectural height, thickness,
Base Z, and persistent DMD ID survive geometry operations. External changes are
not watched and never overwrite DMD edits.

## Object Mode

Object Mode is the default. The viewport and exact Inspector fields support:

- selection and drag-to-move, committed as one command on mouse release;
- X/Y positioning;
- exact width and geometry height;
- rotation around the object bounds center;
- non-zero X/Y scale;
- duplication with a new persistent ID and native DMD provenance;
- Mirror X and Mirror Y with winding normalization;
- left/right/top/bottom/center alignment through one compound command;
- deletion of editable semantic geometry with complete undo.

Numeric fields reject non-finite values. Resize rejects zero or negative
dimensions; scale rejects zero. Rotate permits finite arbitrary angles, while
architectural tooling and Angle Snap continue to favor clean 90° and 45°
results. Distribution and system clipboard interchange are not implemented.

Repeated drag commands sharing one gesture identity compress to one history
entry. Multi-object edits and Align are undo macros.

## Node and edge editing

Node Mode displays vertex handles only for selected objects, avoiding permanent
viewport clutter. It supports:

- vertex selection and multi-selection foundation;
- grid-snapped single and multi-vertex movement;
- edge selection foundation and coherent endpoint movement;
- inserting a vertex on an edge;
- deleting a vertex when the resulting topology remains valid;
- one command per completed vertex/edge drag.

Add/Delete operations validate their proposed result before applying. A closed
polygon cannot be reduced below three vertices. Completed vertex movement may
leave a safely represented invalid footprint so the designer can diagnose or
undo it; it never crashes or reaches Assembly as a ready volume.

Full Bézier-node/handle editing is intentionally absent.

## Semantic-first creation

The Create menu provides Room, Corridor, Solid, Void, and Reference shapes.
The viewport creation adapter snaps both rectangle corners to the current grid
and inherits the active/selected Deck identity, independently of its numeric Z.

- Room and Corridor use `AUTO` construction.
- Solid uses `SOLID` construction.
- Void represents exclusion intent and performs no Boolean CSG.
- Reference is editable planning information and is never extruded.

New objects receive a persistent DMD ID, no SVG source/source-object ID, native
DMD provenance, and current established project defaults. The current safe
fallback uses the existing built-in 160-unit height guidance and shared
16-unit thickness when the project provides no explicit authoring default.

Duplicate also becomes native DMD geometry instead of impersonating the source
SVG object.

## Grid and precision

The complete grid remains 256, 128, 64, 32, 16, 8, 4, 2, and 1, with 16 as the
default structural grid. Object moves, node moves, edge moves, resize requests,
and shape creation use the active grid. Exact normalized coordinates are stored
directly in `.dmd`, avoiding cumulative serialization drift.

The direct viewport interaction performs only a temporary visual offset during
a drag. On release it snaps once, pushes one command, validates once, and lets
the existing content-change pipeline refresh readiness and Assembly. It does
not serialize or run physical generation for every mouse-move event.

## Chamfer and radius

Chamfer replaces one compatible polygon corner with two points at an exact
distance along its adjacent edges. Oversized distances and invalid results are
blocked. Grid-compatible distances such as 8, 16, and 32 naturally produce
45-degree architectural cuts on orthogonal corners.

Corner Radius accepts any positive finite value, including convenient 8, 16,
32, and 64 values. It blocks a radius that reaches or exceeds either adjacent
edge. Radius remains a higher-level `PARAMETRIC_RADIUS` authoring record keyed
to the corner; it is not prematurely flattened into many tiny edges. This
preserves the data later Brush Approximation needs to evaluate segment length,
angular deviation, grid compatibility, complexity, and decomposition.

M14.1 does not claim that the future brush can reproduce the exact curve.

## Geometry validation and status

`EditableGeometryService` adapts semantic footprints to the established
`Footprint2D` topology utility. It reuses its finite-coordinate, edge,
connectivity, minimum-vertex, area, and self-intersection checks. M14.1 reports:

- non-finite coordinates;
- insufficient vertices;
- zero-length edges and consecutive duplicates;
- zero-area polygons;
- self-intersections;
- invalid open/closed topology for the semantic representation.

It also records bounds, width, height, area, edge lengths, and corner angles for
future safety analysis without inventing engine thresholds.

The three statuses have separate meanings:

- **SVG Valid**: the editable vector topology is internally valid.
- **Assembly Ready**: M14 authoring requirements also pass.
- **Brush Safe — NOT EVALUATED**: production idTech4 safety belongs to a later
  Structural Rebuild/Brush Safety milestone.

Invalid completed geometry remains visible and selectable, produces Problems
and Inspector diagnostics, and is excluded from Assembly volumes. Undo restores
the prior valid state.

## Locks, revisions, and future selective rebuild

Committed imports remain locked by default. A locked object stays visible,
selectable, and inspectable, but Object/Node/Edge transforms, resize, delete,
chamfer, and radius commands fail with `COMMITTED_IMPORT_FROZEN`.

The same command boundary recognizes a persistent per-object
`authoring_locked` property. M14.1 does not expose unsafe committed unlocking or
regenerate committed brushes. This avoids an import-wide-only lock architecture
and prepares future selective unlock.

Every completed geometry command advances the object's lightweight
`geometry_revision` and records its last operation. This is the future anchor
for comparing semantic/vector, physical, and generated-detail revisions. The
full dependency graph and Structural Rebuild Unit are intentionally deferred.

The preserved future pipeline is geometry proposal → Structural Rebuild Unit →
Brush Safety → Leak Risk → Assembly/Brush Preview → explicit commit. Future
checks may cover convexity, zero volume, degenerate/coplanar faces, tiny/sliver
geometry, near-coincident vertices, angle fragmentation, Hollow continuity,
opening validity, sealing, grid-safe curves, and decomposition.

## Assembly and persistence

Every completed content command triggers the existing bounded view refresh.
Assembly derives new bounds from current semantic footprints. No command or
workspace switch creates brushes or mutates Physical World.

`.dmd` round trips preserve edited geometry, created IDs, semantics, Deck,
construction, height, thickness, Base Z, original source provenance,
DMD-created provenance, lock/revision properties, parametric radius records,
and unknown extensions. Deterministic JSON persistence is unchanged.

## Manual GUI checkpoint

Automated tests use Qt offscreen mode. For the visible checkpoint:

1. Launch `python -m dmd.gui` and open
   `tests/fixtures/legacy/projects/dmd_m14_reference.dmd`.
2. In SVG/Object Mode, move and resize Extension Room; enter exact X/Y/width/
   height, rotate, scale, undo, and redo.
3. Duplicate and mirror it; multi-select objects and use Align.
4. Enter Node Mode, move a vertex and edge, add/delete a vertex, then undo.
5. Create Room, Corridor, Solid, Void, and Reference shapes.
6. Apply a 16-unit chamfer and a valid radius; inspect SVG/Assembly/Brush
   status distinctions.
7. Create a self-intersection and confirm it remains visible but Assembly
   blocked; undo it.
8. Switch to Assembly and confirm updated derived bounds and Deck separation.
9. Return to SVG and verify Physical World counts did not change.
10. Select the committed Base Room and confirm mutation is blocked.
11. Save, close, reopen, and verify geometry, IDs, provenance, and settings.

No Doom 3 `.map` is used for this checkpoint.

## Current limitations

- No arbitrary polygon-drawing session, Bézier handles, ellipse/circle tool,
  advanced CAD snaps, Distribute, or external clipboard SVG integration.
- Resize handles and a dedicated rotation gizmo are not yet drawn; viewport
  dragging plus exact Inspector controls provide the controlled transform path.
- Radius is preserved parametrically but not visually tessellated in Assembly.
- No committed-object unlock, selective physical rebuild, production Brush
  Safety, leak-risk validation, or dependency graph is implemented.
- Physical Brush generation, topology, Hollow/Opening backends, and `.map`
  serialization are unchanged; engine validation is not required.
