# M8.6 — Connector Placement & Deck Integration

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.6 connects committed M8.5 local layout regions to the M8.4 connector families without changing brush generation, Hollow, or `.map` serialization.

`ConnectorIntent` is a source-independent EXPLICIT/AUTO request. `ConnectorCandidate` preserves local `layout:region` source and target references, semantic Deck IDs, physical Base-Z direction, structural bounds, broad/narrow XY evidence, connection area, available footprint, provenance, and potential connector types. AUTO discovery is deterministic and only proposes candidates; it never creates geometry.

`ConnectorPlacementPlan` evaluates required versus available footprint, cardinal orientation, structural obstacles, existing reservations, and connector-specific parameters. Plans are `VALID`, `AMBIGUOUS`, or `BLOCKED`. Straight-stair feasibility derives step count and total run from the unchanged M8.4 rise/run semantics. A committed stair record references the authoritative `StraightStaircase` with floating treads, but is not automatically inserted into Level brush output. Composite planning was not needed for the initial feasibility layer and the existing composite generator remains unchanged.

Lift planning creates only an inspectable `LiftConnector` scaffold and shaft reservation; MovingPlatform planning keeps preview platform semantics distinct from swept travel reservation. Neither creates runtime entities, scripts, buttons, targets, or motion.

`ConnectorReservation` is semantic architectural space with an XY footprint and Z interval. Commit stores the semantic connector record and committed reservation on the Level. It performs no CSG, opening, Hollow rewrite, brush deletion, or automatic export. Future SVG/Hollow integration can consume these records to avoid filling intended connector space; that consumer is outside M8.6.

The pipeline is `ANALYZE → CANDIDATE → PLACEMENT PLAN → REVIEW/SAFE AUTO → COMMIT`. Analysis and planning are non-mutating; blocked and ambiguous plans cannot commit. Local groups on one Deck remain independent, and Deck IDs never determine direction or elevation.

Automated unit/spatial/regression validation is sufficient because M8.6 introduces no physical geometry behavior, brush topology, extrusion/Hollow behavior, or map-format change. Accordingly no validation `.map` is generated. The deterministic JSON report is the primary artifact. No SVG parser, final metadata schema, generalized CSG, DoorOpening, runtime system, GUI, AAS, or asset import is implemented.
