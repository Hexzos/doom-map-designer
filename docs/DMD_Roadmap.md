# Doom Map Designer Roadmap after Beta 0.2.0

This document records planned work. None of the capabilities below are claimed
as implemented by Beta 0.2.0.

## M15 — Materials & Surface Mapping

Material discovery/browser, face assignment, and texture/UV mapping contracts.

## M16 — 3D Mode + OBJ Import V1

Production 3D interaction and external model assets. OBJ follows `External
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
