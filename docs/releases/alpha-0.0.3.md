# Doom Map Designer Alpha 0.0.3

Alpha 0.0.3 consolidates the M8 vertical-architecture cycle. It adds practical
height/profile authoring, local and stacked Deck semantics, vertical connector
scaffolding, import planning, and connector-space reservation while preserving
DMD's role as an architectural scaffold for DoomEdit.

## Highlights

- Authoring profiles with 16-DU primary and 8-DU complex structural grids,
  adaptive 16-to-8 fallback, and safe custom values.
- Decks with local, disconnected, nested, stacked, and spanning regions;
  Deck identity remains independent from Base Z.
- Straight, L-shaped, and U-shaped staircases using uniform floating treads
  with open undersides.
- Lift/Shaft and MovingPlatform architectural spaces, stops, travel metadata,
  clearances, and swept/reserved volumes.
- Spatial connector validation plus source-independent IncomingLayout and
  reviewable DeckImportPlan workflows.
- AUTO_ABOVE, AUTO_BELOW, CUSTOM_Z, and local polygon-aware conflict analysis.
- Local ConnectorCandidate discovery, placement plans, and conservative
  semantic reservations that do not become exported world solids.
- Expanded deterministic and cross-system regression coverage.

## Tool boundary

Lift/Shaft and MovingPlatform are architectural scaffolds only. They do not
implement functional Doom 3 movers, elevators, buttons, triggers, or scripts.
DoomEdit remains responsible for engine-specific gameplay authoring.

This release does not claim a production generic SVG importer, GUI, DoorOpening
system, Material Browser, OBJ import, terrain generation, 3D Mode, functional
movers, or `.dmd` serialization.

Recommended local tag after the release gate: `alpha-0.0.3`. No remote push is
part of M8.7.
