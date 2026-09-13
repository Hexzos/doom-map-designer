# Doom Map Designer Roadmap

Beta 0.2.5 is the first public-snapshot candidate, based on internal milestone
M15.10. MIT is owner-approved; publication awaits fixture/provenance and binary
compliance review. Later entries are plans, not implemented feature claims.

## M15.10 — Public candidate

SVG/semantic authoring, 2.5D proposals, Brush editing, Grid-only movement,
materials/surface mapping and public-source preparation. Corner Radius remains
experimental; technical tools still need further packaged manual acceptance.

## M15.11 — Postponed until after publication review

Physical CSG correctness and safe single-Brush operations first, then authored
Polygon/Polyline guide integration. Evaluation is not implementation. Address
non-axis Boolean correctness and preservation of unselected components before
expanding workflows. No authored-guide CSG is claimed for Beta 0.2.5.

## M16 — Production 3D Workspace + OBJ Import V1

Not started. Production 3D interaction and external model assets. OBJ follows `External
Asset -> Model Asset -> Model Instance`; it must not become thousands of world
brushes automatically.

## M17 — MAP Import V1

Imported MAP physical geometry is authoritative. Semantic interpretation is
derived/inferred, and unknown entities and spawnargs must be preserved.

## M18 — Procedural / Generative Core

Every generator follows `Analyze -> Candidate -> Constraints -> Proposal ->
Preview -> Validate -> Commit/Bake -> Provenance -> STALE -> Rebuild Affected`.
Generators use deterministic seeds and never mutate Physical World arbitrarily.

## M19 — Structural & Parametric Generation

- Straight Divider, L-Wall, U-Wall, Three-Sided Space, Alcove, 45° Insert,
  Cubicles, Liminal spaces, and Simple Labyrinth;
- Pillars, pillar pairs, four-pillar and perimeter layouts, repeated corridor
  pillars, 45° braces, and Scaffolding;
- Boxes, Chamfered Boxes, Rounded Boxes, server/cabinet, compressor, tank, and
  closed-duct presets;
- Raised Floors, Recessed Floors, Platforms, and Catwalks.

## M20 — Infrastructure & Lighting

Pipes, Cables, Cable Trays, Conduits, Ducts; Manual, Room, Corridor, Location,
Deck, and Procedural Lights; editor-only physical light proxies.

## M21 — Organic & Environmental Generation

Rocks, Rock Clusters, Wall Rocks, Floor Outcrops, Cliff Pieces, Stalagmites,
Stalactites; Organic Mass, Tendrils, Infested Surfaces, Organic Clusters;
Debris and Construction Clutter.

## M22 — Gameplay / Portals / Locations

Gameplay authoring, automatic visportals, and engine integration for Location
Zones.

## M23 — Asset / Interoperability V2

Expanded asset and interchange workflows built on authoritative provenance.

## M24 — Large Project Optimization

Performance, incremental analysis, and large-project scalability.

## M25 — Beta Consolidation / Release Gate

Regression, documentation, compatibility, and release consolidation.
