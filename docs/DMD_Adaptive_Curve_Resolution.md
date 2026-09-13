# M7.3 Adaptive Curve Resolution

M7.3 adds explicit, opt-in production evaluation for M7.2 `ArcSegment` and
`BezierSegment` source geometry. The parametric segments remain authoritative;
an `AdaptiveCurveResolver` produces grouped `LinearSegment` results whose
provenance records the source segment and exact `source_t0`/`source_t1`
interval. Existing `Vertex`, `Edge`, `Footprint2D`, Hollow, Solid, and Doom 3
export code consumes only the evaluated representation.

`CurveResolutionPolicy` centralizes:

- quality mode (`LOW`, `MEDIUM`, `HIGH`, or explicit `CUSTOM`);
- maximum chord error;
- minimum practical Edge length;
- per-curve and per-path segment ceilings;
- maximum subdivision depth;
- the complexity action when requested fidelity exceeds safety limits.

Subdivision measures internal curve points against each candidate chord and
recurses only where flatness requires it. Circular/elliptical arcs also retain
a quality-dependent minimum per swept quarter. Quadratic and cubic Béziers use
the same bounded geometric criterion, so near-linear curves remain simple and
high-curvature regions receive more evaluation. Results are deterministic and
never grid-snapped automatically.

Higher fidelity means more Edges, Walls, brush planes, and decomposition work.
The default therefore favors an editable architectural approximation over
renderer-level fidelity. Diagnostics report successful resolution, reduced
quality, segment/depth limits, minimum-edge conflicts, and geometry too complex
for safe evaluation.

`BoundaryPath.evaluate()` remains deferred for curves unless a resolver is
passed explicitly. With a resolver, mixed open or closed paths become ordinary
production topology and pass existing validation. Canonical source endpoints
avoid a second gap-repair mechanism; M7.1B remains responsible for genuine
source discontinuities.

M7.3 output consists of straight brush-compatible polygon edges. It is not a
native smooth id Tech 4 patch surface, and it does not add specialized curved
Room or Corridor semantics.
