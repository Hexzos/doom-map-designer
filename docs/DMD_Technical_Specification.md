# Doom Map Designer — Technical Specification

Doom Map Designer is a tool that interprets 2D vector geometry, primarily
SVG, as footprints in X/Y, applies extrusion in Z, and generates hollow shells
made of Floor, Walls, and Ceiling using Doom 3/id Tech 4-compatible brushes.

## Structural model

`Project` represents a project, mod, or campaign and owns exportable `Level`
instances. A `Level` may own logical vertical `Deck` divisions and architectural
objects such as rooms. A Deck supplies a `base_z`; it is not a physical floor.

Deck IDs and logical indexes are unique within a Level, indexes may be
negative, and Decks can be queried in `base_z` order. Rooms and Corridors may
carry a `deck_id` and `z_offset`. Their effective interior elevation is resolved
centrally using this priority:

```text
explicit z
    ↓
Deck.base_z + object.z_offset
```

Objects with an explicit Z remain valid without Deck assignment. Missing Deck
references fail clearly when resolution is requested. `Deck != Floor`: Deck is
logical vertical organization, while Floor is physical brush geometry.

`z_offset` is a local elevation within a logical Deck; it does not create a new
Deck. For example, Rooms at offsets 0 and 64 on a Deck with `base_z = 16` have
effective interior elevations 16 and 80 while both remain assigned to that
same Deck.

A Deck's occupied range is the minimum outer structural bottom through the
maximum outer structural top of its assigned Rooms and Corridors, including
Floor and Ceiling thickness. Levels can report adjacent occupied-range overlap
and explicitly suggest a next Deck Z from the lower Deck's highest structural
Z plus clearance, snapped upward to the project grid. Suggestions never move
existing Decks automatically.

TODO: future SVG import may use `data-dmd-deck` or SVG groups/layers such as
`deck_-1`, `deck_0`, and `deck_1`. It may sort definitions, honor explicit Z,
and request or suggest missing placement. A future GUI may provide XY, XZ, YZ,
and 3D views plus a Deck panel with explicit or suggested Z values. Interactive
confirmation and automatic SVG-based Deck placement are not implemented.

`Floor`, `Wall`, and `Ceiling` have distinct semantic roles. Closed XY
footprints use an `ExtrusionDefinition` to produce a `StructuralShell` whose
floor, wall, and ceiling brush collections are all lists. This permits future
convex decomposition of concave shapes. Brushes themselves must remain convex
for id Tech 4.

The initial reusable grid is 16 Doom units. Wall, floor, and ceiling thickness
also default to 16 units but remain configurable.

The geometry pipeline is:

```text
Geometry 2D -> Footprint -> Extrusion -> Hollow shell -> Brushes -> Doom 3 MAP
```

The Doom 3 exporter serializes resolved brushes and entities only; it does not
construct architectural geometry.

## Editable footprint topology

`Vertex` and `Edge` are the authoritative editable 2D topology. A Vertex has a
stable ID and XY coordinates; an Edge references its endpoint Vertex IDs and
derives length and direction dynamically. `Footprint2D` owns ordered Vertices
and Edges, verifies real connectivity and closure, and exposes bounds, center,
signed/absolute area, winding, convexity, and editing operations for moving,
splitting, and removing topology.

An Edge generates a structural Wall, but `Edge != Wall`. Likewise,
`Vertex != Connector`. Brushes are generated output and are rebuilt after an
edit; they are not the authoritative design geometry. Editable operations are
UI-independent in preparation for a future command-based undo stack.

M4 extrusion accepts closed, non-self-intersecting convex footprints. It
normalizes winding to counter-clockwise for geometry generation, offsets the
convex boundary for structural thickness, and produces a hollow
`StructuralShell` containing Floor brushes, one Wall brush per Edge, and
Ceiling brushes. Diagonal Edges are supported. Concave decomposition, solid
extrusion, curves, and open `WallPath` generation are not implemented.

Legacy rectangular Rooms retain their existing constructor and opening
pipeline. Rooms may alternatively be created with `Room.from_footprint()`.
Openings on arbitrary or diagonal Edges remain future work.

TODO before SVG import: expand intersection validation and topology diagnostics
as needed for real-world SVG input. Future SVG parsing should create Vertex and
Edge topology directly. A future GUI should call core operations such as
`move_vertex`, `move_edge`, `split_edge`, and `remove_vertex`; moving connected
architecture may later trigger Connector, Corridor, and Opening recalculation.

## Geometry analysis, concavity, and Solids

Closed geometry is not automatically a Hollow Room. M5 introduces
`GeometryComplexityAnalyzer`, `GeometryAnalysisResult`, and centralized
`GeometryLimits`. Analysis considers topology validity, self-intersection,
Vertex/Edge counts, area, convexity, edge length, internal angles, estimated
convex parts and brushes, wall-strip clearance, and requested wall thickness.
It reports separate `hollow_supported` and `solid_supported` decisions with
structured warnings and errors. Complexity is contextual and classified as
Simple, Moderate, Complex, or Unsupported.

Simple concave polygons are deterministically decomposed through ear clipping.
Every resulting part must be convex and positive-area, and their summed area
must match the source footprint. Concave Hollow Floors and Ceilings use those
convex parts, while Walls continue to derive only from original boundary Edges;
decomposition seams never create Walls. Wall-thickness feasibility rejects
non-adjacent strip clearance that would collapse, and configured part/brush
limits prevent accidental output explosion.

`Solid` is a separate semantic object representing a filled structural volume.
Convex Solids use one brush; concave Solids use validated convex pieces. A
failed Hollow request is never silently converted to Solid, even when analysis
reports Solid as a viable alternative.

Circle geometry is represented as a configurable straight-edge polygon
approximation, with optional explicit grid snapping and segment limits. Actual
curves are not supported.

The future SVG decision pipeline is:

```text
SVG Shape -> Vertex/Edge -> Footprint2D -> Geometry Analysis
          -> Explicit Semantic Intent -> Hollow / Solid / Review / Skip
```

Unsupported future imports should be skipped and grouped for review rather
than repaired or converted automatically. SVG parsing and that review UI are
not implemented.

## Editable convex decomposition

Concave structural surfaces use a deterministic, editability-oriented merge
pass after initial ear clipping. Only parts sharing a positive-length boundary
are candidates. Their union is accepted only when its reconstructed convex
hull is valid and preserves the combined area. Merging repeats until no valid
convex union remains.

Candidate selection prioritizes validity and area preservation, then fewer
parts, removal of multi-signal slivers, fewer diagonal and non-grid seams, and
more proportional areas. Existing topology is preferred and the source
Footprint is never distorted. These practical heuristics do not claim a
globally optimal convex partition.

Floor and Ceiling are composite logical structural surfaces: each remains one
semantic surface while owning zero or more physical brush parts. Both reuse the
same 2D subdivision plan when no cutout differs between them. A decomposition
seam is implementation geometry—not a designer Edge, Wall, Opening, or
Connector—although it may remain visible as a selectable brush boundary in
DoomEdit. Hollow Walls continue to come only from original Footprint Edges.

Future Floor/Ceiling holes should operate through 2D footprint difference,
optimized convex decomposition, and extrusion rather than generic 3D CSG.
Cutouts and polygon difference are not implemented in M5.1.

## Connections and structural openings

A `Connector` is a logical, world-space interface owned by an architectural
object. It records position, facing normal, usable passage width and height,
and connection state. Corridors expose persistent Start and End Connectors;
Rooms may own multiple wall Connectors.

A `Connection` is the logical relationship between two compatible Connectors.
It requires coincident positions, equal dimensions, opposing normals, and
available endpoints. Levels retain these relationships without exporting them
as Doom entities.

An `Opening` is different: it is the physical absence and reconstruction of
part of a Wall. Room-to-Room Corridor connections derive Opening dimensions
from their Connectors, then generate positive wall fragments around the
passage. A `Corridor` remains the architectural space between regions.

Doors and visportals may later be associated with Connections and Openings,
but neither system is currently implemented.

Horizontal Connectors relate architecture at a compatible elevation within a
Deck-aware layout. Deck assignment affects effective Z only and never shifts
an object's X/Y coordinates. Connections remain local to their explicitly
chosen object identities; no cross-Deck relationship is inferred. A future
Vertical Connector may model stairs, lifts, shafts, or other transitions
across Decks, but no such connector is currently implemented.

## Future SVG interpretation

TODO: closed valid SVG geometry becomes a `ClosedArea`, then a hollow shell.
Open valid SVG geometry becomes a `WallPath` and produces walls only. Invalid
geometry becomes a validation issue.

Reserved metadata names are `data-dmd-type`, `data-dmd-name`, `data-dmd-deck`,
`data-dmd-z`, `data-dmd-z-offset`, `data-dmd-height`,
`data-dmd-wall-thickness`, `data-dmd-floor-thickness`, and
`data-dmd-ceiling-thickness`. `data-dmd-floor` is not used for architectural
storeys.
