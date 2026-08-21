# Changelog

## 0.1.0-beta - 2026-08-21

- Added M9 deterministic opening discovery, validation, and transactional
  physical wall-opening commits for compatible Room/Corridor contacts.
- Added M10 production SVG parsing with transforms, path flattening, semantic
  metadata, construction overrides, diagnostics, and stable source identity.
- Added M11 end-to-end SVG-to-brush planning and atomic physical commit through
  the existing Deck, Hollow/Solid, opening, validation, and map serializers.
- Added deterministic Beta reference SVG, planning/build reports, and editable
  Doom 3 `.map` output.
- Validated the Beta reference in DoomEdit/`dmap`: 21 world brushes, 3 entities,
  `.proc` and `.cm` output, collision data, and no leak or fatal geometry error.

## 0.0.3-alpha - 2026-08-20

- Added M8 vertical architecture, authoring profiles, and independent
  clear-height, thickness, grid, Base-Z, and Deck semantics.
- Added local, nested, stacked, disconnected, and spanning Deck regions.
- Added straight, L-shaped, and U-shaped floating-tread stair geometry.
- Added architectural Lift/Shaft and MovingPlatform scaffolds; these are not
  functional Doom 3 movers or scripts.
- Added source-independent IncomingLayout analysis and DeckImportPlan commit
  workflow with local XY broad/narrow-phase checks and vertical placement.
- Added local ConnectorCandidate, ConnectorPlacementPlan, and semantic
  ConnectorReservation workflows.
- Consolidated M8 invariants, deterministic reporting, and release validation.

## 0.0.2-alpha

- Previous Alpha 0.0.2 release.
