# M8 Architecture Summary

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Product flow and responsibilities

The authoritative flow is SVG Mode -> 2D architecture and semantics ->
Extrusion/Hollow -> Brush Mode -> 3D Mode -> `.map` -> DoomEdit. SVG Mode owns
layout and pre-extrusion semantics. Extrusion/Hollow creates structural
geometry. Brush Mode owns structural brush editing and structural CSG. 3D Mode
will own prefab and visual/detail authoring. DoomEdit owns movers, doors,
scripts, triggers, AI, gameplay entities, and final engine work.

DMD semantics are richer than Doom 3 `.map` primitives and DMD remains an
architectural scaffold, not a DoomEdit replacement.

## M8 inventory

- M8.0 establishes vertical architecture without treating floors as Decks.
- M8.1 adds authoring and height profiles with validation and safe overrides.
- M8.2 introduces Deck regions.
- M8.3 supports local, disconnected, nested, stacked, and spanning Decks.
- M8.4 adds explicit vertical connectors, floating-tread straight/L/U stairs,
  Lift/Shaft and MovingPlatform scaffolds, and spatial safety validation.
- M8.5 adds source-independent IncomingLayout analysis and reviewable,
  non-mutating DeckImportPlan decisions before commit.
- M8.6 adds local ConnectorCandidate discovery, ConnectorPlacementPlan, and
  semantic ConnectorReservation commit.
- M8.7 consolidates these contracts and gates Alpha 0.0.3.

## Deck and profile invariants

A Deck is a semantic architectural grouping, not a global floor number. Its ID
does not encode Base Z. One Deck may contain disconnected regions, different
local heights, or geometry sharing XY at different Z. DeckStack describes a
relationship and does not impose one global hierarchy.

Clear height, structural thickness, grid, Base Z, and Deck ID remain independent.
The primary structural grid is 16 DU, the complex grid is 8 DU, and adaptive
authoring may fall back from 16 to 8. Precision of 4 DU or finer warns rather
than becoming universally invalid. Guided clear heights are 128, 144, 160,
192, and 256 DU; guided thicknesses are 8, 16, and 32 DU. Safe custom values
remain valid.

## Import and connector planning

IncomingLayout is independent of SVG XML, applications, colors, and metadata.
The enforced import flow is Analyze -> Plan -> Review/Auto -> Commit. Analysis
does not mutate the project, blocked plans cannot commit, and automatic
acceptance is reserved for safe resolved plans. Bounds provide the broad phase;
polygon/region relationships provide the narrow phase.

Connector existence requires explicit intent. Discovery stays local to region
pairs. The authoritative flow is ConnectorCandidate -> ConnectorPlacementPlan
-> ConnectorReservation -> Commit. Planning is non-mutating. Reservations are
analytical metadata and do not automatically create worldspawn brushes, CSG
subtractions, Hollow mutations, or exported solids.

Floating treads are the authoritative stair strategy. Treads retain uniform
thickness; rise is measured between top surfaces; run and width remain stable;
the underside stays open. Lift/Shaft stores architectural shaft, stop,
clearance, placeholder, and travel-volume data. MovingPlatform stores platform,
position, path, and swept-volume data. Neither creates runtime behavior.

## Future boundaries

A future shared CSG engine may serve Brush Mode and 3D Mode, distinguishing
sealing-sensitive structural CSG from detail CSG. A future Material Library may
combine game and project materials with validation and per-face/role assignment.

Future SVG interpretation will accept DMD-prepared and generic valid SVG, using
authority in this order: explicit DMD metadata, recognized grouping, semantic
color, geometric/topological inference, user review, then safe fallback. Future
classification may use area, compactness, elongation, width distribution,
skeletons, curvature, neighbors, and topology—not aspect ratio alone. Official
quickstart/reference SVGs belong to that importer milestone.

Deferred beyond M8: production SVG parsing, Room/Corridor classification,
semantic color and metadata schemas, official SVG templates, DoorOpening and
horizontal-opening architecture, Brush/3D GUIs, shared CSG workflow, Material
Browser and texture import, SnapMap-like authoring, OBJ import, generative
decoration, terrain, `.dmd` serialization, and advanced reverse `.map` import.

## Validation and handoff

Unit, integration, domain, geometry, deterministic-report, regression, and
static checks are primary. A `.map` is generated only when physical geometry,
brush topology, Extrusion/Hollow, serialization, or otherwise uncovered
engine-specific behavior changes. M8.7 changes none of those, so DoomEdit
validation and a final validation map are not required.
