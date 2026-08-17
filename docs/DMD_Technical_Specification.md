# Doom Map Designer — Technical Specification

Doom Map Designer is a tool that interprets 2D vector geometry, primarily
SVG, as footprints in X/Y, applies extrusion in Z, and generates hollow shells
made of Floor, Walls, and Ceiling using Doom 3/id Tech 4-compatible brushes.

## Structural model

`Project` represents a project, mod, or campaign and owns exportable `Level`
instances. A `Level` may own logical vertical `Deck` divisions and architectural
objects such as rooms. A Deck supplies a `base_z`; it is not a physical floor.
Objects may later resolve elevation from an explicit Z or from
`deck.base_z + z_offset`.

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

## Future SVG interpretation

TODO: closed valid SVG geometry becomes a `ClosedArea`, then a hollow shell.
Open valid SVG geometry becomes a `WallPath` and produces walls only. Invalid
geometry becomes a validation issue.

Reserved metadata names are `data-dmd-type`, `data-dmd-name`, `data-dmd-deck`,
`data-dmd-z`, `data-dmd-z-offset`, `data-dmd-height`,
`data-dmd-wall-thickness`, `data-dmd-floor-thickness`, and
`data-dmd-ceiling-thickness`. `data-dmd-floor` is not used for architectural
storeys.
