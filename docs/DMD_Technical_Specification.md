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
