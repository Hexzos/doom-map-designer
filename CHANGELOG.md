# Changelog

## Beta 0.2.5 — M15.10 (candidate, not published)

- Public version: Beta 0.2.5; internal milestone: M15.10.
- MIT license confirmed by the owner, Copyright (c) 2026 Hexzos.
- Added compilation guidance; binary licensing/provenance review remains pending.

- Grid-only runtime snapping with a shared DoomEdit-compatible world origin;
  zoom preserves the selected Grid size. AutoSnap/Smart Guides are inactive.
- Stabilized independent SVG movement gestures and their Undo boundaries.
- Brush workflow improvements and authored Polygon/Polyline construction
  foundation, without authored-guide CSG.
- Materials/VFS browsing, face-attached texture mapping, size presets and
  coverage categories; material previews are not a full shader renderer.
- FOV propagation corrections and Ctrl+Tab view cycling.
- Player Spawn placement groundwork; latest publication checks do not establish
  full manual acceptance for all technical drag/drop workflows.
- Corner Radius/per-node work remains experimental and requires correction.
- Isolated public selection passed 1571 tests on 2026-09-12; packaged load/save
  smoke passed. Canonical fixtures are separate from private research data.
- Authored-guide CSG is postponed to M15.11 correctness work; M16 is not started.

The entries below are historical development checkpoints. Their recorded gates
and feature terminology describe those checkpoints, not current publication
approval or current runtime snapping. M15.8 was subsequently accepted manually
and frozen; fixture/provenance and binary compliance review still block publication.

## M15.8.9 / M15.8.10 — Integrated acceptance gate

- Ran the complete automated suite: 1475 passed, 0 failed, 0 skipped in
  111.92 seconds.
- Regenerated the integrated fixture through the canonical exporter and passed
  real Doom 3 `dmap`: 17 brushes, 78 planes, 4 entities, `.proc`/`.cm`, zero
  leaks, degenerates and fatal geometry errors.
- Rebuilt the Windows package and passed its packaged load/save smoke test.
- Recorded `M15_8_BLOCKED` only because the required human A-H visual campaign
  has not yet been performed on the exact packaged executable. M15/publication
  state is unchanged and M16 was not started.

## Unreleased — M15 Materials and Surface Mapping

- Added cached, profile-driven idTech4 `.mtr` discovery with Base/Mod precedence,
  provenance, search, reload and structured diagnostics.
- Added face-level `SurfaceState`, finite brushDef3 texture matrices, material
  assignment, Shift/Scale/Rotate, Reset, Fit, Align and surface copy/paste services.
- Added undoable face/brush/multi-selection commands, Physical World override
  tracking, deterministic CSG inheritance and Visportal technical materials.
- Persisted non-default face state while retaining compatibility with legacy V1
  projects and preserving unresolved custom material names.
- Added the non-modal Material Browser and integrated material diagnostics into
  Problems.
- Added public repository provenance/content audits and third-party notices.

## M14.17 — Semantic / Physical Construction Normalization

- Normalized Room, Corridor and semantic Solid output as owned convex physical solid brushes with construction roles.
- Added non-destructive, thickness-aware and Z-aware closed-boundary authority for open Solid walls.
- Added termination, split, exact endpoint, redundant overlap and partial suppression diagnostics.
- Preserved Void, explicit CSG, openings, source SVG, persistence and physical overrides.
- Added the official M14.17 MAP fixture and internal validation report.
- Validated the fixture in DoomEdit and `dmap`: 28 world brushes, `.proc` and `.cm` generated, zero leaks, degenerates and fatal geometry errors.

## Unreleased — M14.12

- Added screen-space group and individual physical transform handles with live
  preview, Esc cancellation, shared-pivot multi-group transforms, and one-step
  Undo commits.
- Added conservative wall-only junction cleanup with protected-opening,
  material-boundary, ambiguous-overlap, and idempotence diagnostics.
- Added explicit safe convex wall merge with unlock, role, owner, material, and
  opening guards plus persisted merge provenance.
- Enforced granular unlock before deleting generated child brushes; complete
  group deletion remains atomic.
- Added the M14.12 `.dmd`, `.map`, JSON validation artifacts and 1138-test gate.
- Protected Room↔Corridor alignment by automatically including every connected
  opening owner in group transforms and blocking unsafe individual opening-wall
  transforms. Validation editing fixtures are now isolated from the authored
  architectural network.
- Added the mandatory historical-crash SVG completion gate; engine and GUI
  results remain pending until their corresponding phases are actually run.
- Completed historical SVG Phase A with the unchanged 13-shape source: affine
  transformed rectangles are no longer omitted, explicit STANDARD curve
  approximation is persisted, nine exact openings are planned, and 162 safe
  brushes serialize deterministically without a crash.
- Recorded historical SVG Phase B as passing DoomEdit/`dmap`, PROC, collision,
  and leak validation with 162 world brushes. Two non-fatal backwards-triangle
  warnings remain explicitly recorded.
- Established symmetric common-edge normalization as the permanent
  Room↔Corridor wall-junction rule: both vector boundaries resolve to identical
  snapped coordinates before extrusion, without residual overlap brushes.

## 0.2.0-beta - 2026-08-24

### Native Projects and GUI

- Added the deterministic `.dmd` V1 project format with Sources, Semantic World,
  Physical World, import sessions, provenance, extensions, and multi-Deck state.
- Added the PySide6 editor shell, SVG/Assembly/Brush workspaces, project and
  diagnostic panels, undo/redo, grid foundations, autosave, and recovery.
- Added the reproducible Windows one-folder packaging checkpoint.

### SVG authoring and Assembly

- Added production SVG import into persistent semantic objects, controlled
  geometry editing, semantic/Deck/construction controls, revisions, selective
  locks, Location Zones, and non-mutating Assembly preview.
- Added Brush and structural safety diagnostics with explicit readiness states.

### Physical World and persistence

- Added transactional physical generation, direct-dependency selective rebuild,
  and preservation of unrelated geometry.
- Added the Brush Workspace and distinct `GENERATED_PHYSICAL`,
  `GENERATED_MODIFIED`, and `MANUAL_PHYSICAL` provenance behavior.
- Added deterministic save/reopen and MAP export from the persisted Physical World.

### Engine validation

- Validated the generic SVG → HOLLOW → `.dmd` → MAP reference through DoomEdit
  and `dmap`: 18 world brushes, 3 entities, 46 planes, generated `.proc` and
  `.cm`, collision output, and no leak, degenerate-brush, or fatal geometry error.
- Recorded `node without a volume` as a non-fatal observation for the open
  validation fixture.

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
