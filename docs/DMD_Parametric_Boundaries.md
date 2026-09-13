# DMD Parametric Boundaries

M7.0 adds a source-geometry layer above the production `Vertex`, `Edge`, and
`Footprint2D` topology. A `BoundaryPath` retains ordered `BoundarySegment`
objects and evaluates them into an ordinary production footprint. Existing
Room, Hollow, Solid, decomposition, and Doom 3 export code continues to consume
only that evaluated linear geometry.

`LinearSegment` has deterministic production evaluation. `ArcSegment` and
`BezierSegment` preserve coherent future curve intent and generic provenance,
but their production evaluation is explicitly deferred. They are never
silently replaced with endpoint-to-endpoint lines. SVG arc/Bézier import,
adaptive sampling, and patch generation are outside M7.0 and M7.1.

M7.1 is the first parametric boundary editing operation. A `BevelDefinition`
retains its stable identity, source corner, adjacent source-segment identity,
distance, segment count, mode, and optional provenance:

- `CHAMFER` creates one linear corner replacement.
- `POLYGONAL_BEVEL` creates a bounded sequence of linear replacements that
  approximates a rounded corner without claiming circular-radius semantics.

Evaluation always regenerates from the unchanged source `BoundaryPath`.
Definitions can therefore be edited or removed without incrementally moving
generated vertices. Multi-corner application validates the complete candidate
state before commit. Production support is limited to convex corners; reflex
and degenerate corners are rejected with structured diagnostics.

Parametric intent and evaluated geometry deliberately remain distinct. Future
manual editing of evaluated vertices will need an explicit conflict policy; it
must not silently rewrite or discard the parametric definition.

M7.2 connects M6 parsed SVG commands to this boundary model. Elliptical arcs
retain corrected center/radii, axis orientation, sweep, and effective affine
basis; quadratic and cubic Béziers retain their transformed controls and kind.
Curves provide point, tangent, bounds, and bounded-length queries without
creating production vertices. Curve endpoint gaps are visible to M7.1B, while
tangent-based repair remains deferred. Production tessellation and curved
structural export remain later milestones.

SVG parametric paths receive the same canonical document-level orientation
conversion as M6 linear topology. The reflection is applied after nested SVG
transforms and before `BoundarySegment` construction, including arc basis
vectors and Bézier controls. Original command values remain in provenance.
Closed evaluated SVG paths request canonical counter-clockwise production
winding after the reflection.
