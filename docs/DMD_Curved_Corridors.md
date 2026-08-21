# Curved Corridors

M7.5 represents a curved Corridor as authoritative parametric source geometry:

```text
BoundaryPath centerline + constant width
        -> evaluated centerline
        -> left/right offsets and caps
        -> closed production Footprint2D
        -> existing Hollow pipeline
```

The source centerline may contain `LinearSegment`, circular or elliptical `ArcSegment`, and quadratic or cubic `BezierSegment` geometry. `AdaptiveCurveResolver` supplies the production sampling; M7.5 does not introduce a second curve tessellator. The resulting straight boundary edges generate ordinary editable Doom 3 Wall brushes, while Floor and Ceiling use the established convex-decomposition path.

## Joins and caps

`MITER` intersects neighboring offset lines and applies a centralized miter limit. A join exceeding that limit falls back to `BEVEL` and records `CORRIDOR_MITER_LIMIT_EXCEEDED`. `BEVEL` cuts the exterior corner while retaining a valid intersection on the interior side. `BUTT` caps terminate perpendicular to the endpoint tangent. `SQUARE` caps extend both ends by half the Corridor width.

M7.5 supports open centerlines. Closed loop/ring Corridors are explicitly deferred because a ring requires inner-boundary/CSG representation that the current single-footprint Hollow pipeline does not yet provide.

## Feasibility and provenance

Width must be finite and at least the configured practical minimum. Circular and elliptical arc radii are checked against half-width before offset construction. Centerline self-intersections and offset/cap self-intersections are rejected; tight arbitrary curves may also fail existing Hollow wall-overlap and minimum-edge validation.

The Corridor retains its centerline, width, join/cap modes, resolution policy, evaluated result, and last valid production footprint. Re-evaluation commits atomically, so an invalid width or centerline edit does not replace the last valid footprint. Each boundary edge records `LEFT`, `RIGHT`, `START_CAP`, or `END_CAP` together with its source centerline segment and available parameter interval.

## SVG authoring

The supported explicit form is:

```xml
<path data-dmd-type="corridor"
      data-dmd-corridor-mode="centerline"
      data-dmd-width="128"
      data-dmd-join="MITER"
      data-dmd-cap="BUTT"
      d="..." />
```

`data-dmd-width` is authoritative. If absent, DMD uses the centralized default Corridor width. SVG `stroke-width` remains visual and is not treated as structural width. Multiple disconnected subpaths require review and are never bridged automatically. Deck Region envelopes are not Corridor centerlines.

M7.5 does not create Room connections, openings, Doors, junctions, variable-width or vertical Corridors, patches, or Deck/Z behavior.
