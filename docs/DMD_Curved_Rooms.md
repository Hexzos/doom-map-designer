# M7.4 Parametric Curved Rooms

A parametric Room retains two deliberately separate representations:

- `boundary_source`: the authoritative `BoundaryPath` containing linear, arc,
  and Bézier design intent;
- `footprint`: the evaluated production `Footprint2D` consumed by existing
  Hollow, Floor, Wall, Ceiling, decomposition, and exporter code.

`Room.from_boundary_path()` accepts the shared M7.3
`CurveResolutionPolicy`. `reevaluate_boundary()` deterministically rebuilds
the evaluated footprint after source parameters or resolution settings change,
without replacing the logical Room, its stable ID, Deck/Z assignment, metadata,
or provenance. Legacy footprint-only Rooms are unchanged.

Manual edits to evaluated vertices are not reverse-solved into curves. Core
callers can mark the Room `EVALUATED_GEOMETRY_MODIFIED`; parametric reevaluation
returns it to `SYNCHRONIZED`. A future GUI must choose an explicit conflict
policy rather than silently changing either representation.

Each evaluated boundary Edge creates one ordinary straight wall brush. Wall
provenance records the Room, source `BoundaryPath`, source segment, and
parameter interval, allowing a logical curve to own multiple physical Walls.
Floor and Ceiling continue using M5/M5.1 decomposition, including concave
evaluated footprints; decomposition seams never become Walls.

Open paths, deferred intentional openings, self-intersections, unsafe wall
clearance/tight radii, tiny evaluated Edges, and excessive complexity block
Hollow generation with structured diagnostics. SVG curve-preserving Room
import applies M7.3.1 orientation once and retains element/command provenance.

M7.4 walls are editable polygonal brush approximations. They are not native
smooth patches, and M7.4 adds no curved Corridor or Z-curve behavior.
