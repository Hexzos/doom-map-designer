# M14.15 Multi-Strategy Extrusion and Brush Coprocessor

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.15 adds a deterministic strategy-analysis layer between resolved semantic
construction and physical commit. DMD remains authoritative for semantics,
Deck/Z intent, source geometry, Physical World ownership, transactions, and MAP
export. The coprocessor accepts only normalized DMD XY geometry after the
M14.13 Semantic Spatial Resolver.

## Pipeline and modes

The production path is `semantic resolver → native extrusion → coprocessor
audit/repair analysis → fidelity and safety gates → Physical Proposal → Generate
→ official DMD MAP exporter`.

- `AUDIT` is the M14.15 default. It records a competing local analysis but never
  replaces a valid native proposal.
- `REPAIR` permits fallback selection only when native generation is invalid and
  the candidate passes topology, safety, and high-fidelity gates.
- `AUTO` is represented by the deterministic evaluator but remains deferred
  until representative DoomEdit/dmap evidence is available.

The mode is project policy (`m14_15_coprocessor_mode`). Workers return immutable
`CoprocessorResult` values and never mutate Project, Decks, source vectors,
Physical World, or MAP files. Results are sorted by stable region ID at the
global merge barrier, making serial and parallel execution equivalent.

## Intermediate representation and feedback

`BrushCandidate` records XY footprint, Z interval, family, semantic/region
owner, provenance, material role, strategy, and diagnostics. It is not MAP text.
`CoprocessorContext` carries DMD-owned complexity, primary successes/failures,
openings, neighbors, grid/fidelity policy, and known engine warnings.

`CoprocessorResult` returns preserved/repaired/rejected components, risks,
repairs, fidelity, warnings, and explicit `CapabilityRequest` values. Missing
curve intent, shared boundaries, precision, triangulation, CSG, neighbor, or
engine evidence is reported rather than guessed. `CapabilityMatrix` aggregates
both successful techniques and gaps for future milestones; it does not modify
algorithms at runtime.

## Geometry policy

The complexity classifier combines vertices, concavity, diagonals, holes,
minimum edge, estimated pieces/brushes, and spatial relationships—not area
alone. Vertex analysis distinguishes collinear, orthogonal convex/concave,
bevel, diagonal, oblique, and curve samples. An authored short bevel is
preserved; the historic 48-unit value is only a cleanup signal when provenance
explicitly says `CLEANUP_CANDIDATE`.

Triangles are evaluated for area, edge length, angles, aspect ratio, and
near-collinearity. Safe triangles remain triangles. Unsafe geometry requests
local repair or returns a safe limitation; no residual is silently deleted and
no naive fan triangulation is introduced. DMD's existing deterministic
ear-clipping plus exact area checks remains the safe triangulation authority.

Orthogonal L/U geometry can use vertex-coordinate cell decomposition. Cells
are merged deterministically into maximal rectangles. This preserves exact area
and orientation without uniform micro-grid subdivision. Existing DMD hollow
shell construction continues to share one accepted decomposition for floor and
ceiling and emits one meaningful wall candidate per perimeter segment.

Curves/bevel chains are protected. Polygon samples without radius/arc metadata
produce `NEED_CURVE_METADATA`; aggressive orthogonalization is forbidden.
Simplification defaults to off. There is no unconditional `buffer(0)`, global
semantic floor union, universal long-span split, or direct coprocessor MAP
writer.

## Prototype research disposition

The supplied `coproc` package was reviewed as a single research prototype. DMD
adopts its useful ideas—not its architecture:

- vertex/risk classification informed `GeometryRiskAnalyzer`;
- joint categories informed the local, non-destructive `JointResolver` policy;
- rectilinear decomposition informed DMD's exact vertex-coordinate cells;
- long-wall splitting became `LongWallAnalyzer`, which only reports a budget
  and requires an explicit engine-approved span before recommending splits;
- residual handling became `SafeResidualResolver`, which accepts independently
  proven triangles and otherwise requests a safe triangulation capability;
- prototype brush output terminates at DMD `BrushCandidate`/Proposal data.

Rejected production behaviors include Shapely `buffer(0)` repair, automatic
orthogonalization, `simplify_u=48`, discarded residuals, fan triangulation,
fixed 512/1024 spans, global floor union, standalone SVG coordinate parsing,
and both prototype MAP writers. Prototype `.map` files are comparison fixtures
only and carry no engine-valid claim without a matching DoomEdit/dmap receipt.

## Fidelity and strategy choice

Fidelity reports area ratio, symmetric-area evidence, perimeter difference,
maximum/mean boundary deviation, maximum vertex displacement, and modified
vertex count. Exact equivalent boundaries report zero loss. Candidates are
ranked by validity, semantic/topology preservation, sealing, fidelity, joint
safety, brush count, then estimated BSP cost. Lowest brush count alone never
wins. Valid-but-expensive output is reported as an improvement opportunity, not
as a failure.

## Packaging and dependencies

The current implementation is pure Python and uses existing DMD geometry
services. Shapely is not required or packaged. Production has one plane
convention (`dmd.core.geometry`) and one MAP exporter.

## Known limitations

- AUTO selection is deferred pending engine evidence.
- Exact non-equivalent polygon symmetric difference requires a validated
  boolean backend; current acceptance never relies on the conservative area
  delta alone.
- Advanced curved-region reconstruction and complex CSG assistance return
  capability requests rather than destructive approximations.
- Large-brush splitting is diagnostic-only until DoomEdit/dmap thresholds are
  established.
- Official DoomEdit/dmap validation remains an external/manual gate when the
  engine toolchain is unavailable.

The reproducible capability and strategy report is generated by
`[historical local artifact; not distributed]`.

## Engine Validation

M14.15-EV generates six integrated fixtures through Semantic World, Physical
Commit, the M14.15 audit/repair gate, and the official DMD MAP exporter:
`native`, `concave`, `diagonal`, `repair`, `curve`, and `large`. Automated
validation checks MAP structure, plane-solid convexity and volume, finite
coordinates, Z ranges, ownership, XY orientation, fidelity, source immutability,
and repeat export determinism. A known cuboid separately verifies the DMD plane
convention and exact six-axis bounds.

The narrow rectilinear repair fixture produces a real native zero-length-edge
failure. REPAIR records that failure, applies exact rectilinear decomposition,
passes the physical plane-solid gate, retains zero footprint fidelity delta,
and reaches the official exporter. AUTO remains deferred.

The external engine run found and confirmed one exporter defect: the diagnostic
`info_player_start` used the bounding-box center, which can be outside a
concave footprint. DMD now preserves that center when it is inside and otherwise
selects a deterministic point in the largest convex footprint region.

Final retesting passed all six fixtures in DoomEdit and dmap. Every fixture
produced `.proc` and `.cm`/collision output with zero leaks, zero degenerate
brush errors, and zero fatal geometry errors. The large fixture retains one
`node without a volume` warning; it is classified as non-blocking because BSP,
outside fill, `.proc`, collision generation, and all 26 brushes completed.
Results and warning classifications are preserved in
`[historical local artifact; not distributed]`. M14.15 is
`COMPLETE`; AUTO remains intentionally deferred.
