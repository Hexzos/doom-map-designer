# M7.1B Topology Tolerance, Gap Intent, and Safe Repair

M7.1B analyzes disconnected source-boundary endpoints before production
extrusion. It separates numerical `geometry_epsilon`, candidate
`join_tolerance`, automatic `repair_tolerance`, and architectural
`opening_threshold`. These configurable values are DMD authoring/import
heuristics, not Doom 3 engine limits. Absolute distance is considered together
with average local edge length and object scale.

The deterministic classifier distinguishes `LIKELY_ACCIDENTAL`,
`LIKELY_INTENTIONAL`, `AMBIGUOUS`, `EXPLICIT_OPENING`, and `UNREPAIRABLE`.
Explicit metadata takes priority. Larger passage-like gaps become semantic
`OpeningCandidate` records rather than automatically constructed Openings or
Connectors. An intentional vector gap is not automatically a sealed Doom 3
opening; structural materialization remains future work, and unresolved paths
are blocked from direct Hollow/Solid extrusion.

Repair planning follows the surrounding geometry before proximity: exact
snap, collinear continuation, line intersection (orthogonal or arbitrary),
local repeated coordinates/angles, grid evidence, and finally distance.
Only high-confidence proposals within safe thresholds are applied. Medium/low
confidence and multiple plausible targets require review. Each applied repair
is recorded in a `TopologyRepairRecord`; invalid production topology causes a
transactional rollback.

When a `BoundaryPath` exists, repair updates its source `LinearSegment`
topology and then reevaluates production `Vertex`/`Edge` geometry. Active
bevel conflicts require review so `BevelDefinition` provenance is preserved.
Legacy topology and M6.2 SVG topology use compatible adapters. Imported DMD
topology may be repaired, but the source SVG document is never rewritten.

Curve endpoint/tangent repair, SVG curve production conversion, automatic
Opening/Connector materialization, and GUI repair workflows remain deferred.
