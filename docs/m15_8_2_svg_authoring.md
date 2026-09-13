# DMD M15.8.2 — SVG Authoring UX

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

Status: `M15_8_2_PASS`

SVG remains the authoritative XY authoring workspace. No vertical extrusion or
Deck workflow was moved into SVG.

## Delivered

- Removed the fake Rounded Rectangle primitive. Corner Radius remains an edit.
- Added Diamond and one parameterized regular-polygon implementation with
  3/4/5/6/8/12-side quick presets.
- Added safe closed Polygon/Polyline drawing: click nodes, Enter or first node
  closes, Esc cancels, and commit is one Undo transaction.
- Consolidated display modes to Outline + Tint, Semantic Outline and Source
  Styling.
- Reworded curve approval as `Use Standard Curve Quality` and consolidated
  Lock/Unlock into one contextual toggle.
- Centralized the conservative authoring extent at ±65,536u for reuse by
  physical/spatial editors. This is an editor safety policy, not a float limit.
- Rotation metadata is normalized to `[0, 360)`.
- Scale delta mapping is `-100%=0.1x`, `0%=1x`, `+100%=2x`; zero/negative scale
  is rejected and viewport handles share the 0.1x floor.
- Numeric and viewport transforms refresh the same panel through the document
  content-change path.
- Geometry AutoSnap remains authoritative over Grid; previews derive from the
  immutable drag-start geometry and equal committed coordinates.

## Deliberately deferred

- Pen/freehand: no validated simplification and closed-footprint contract yet.
- Bevel: the legacy core is not wired to current editable geometry validation,
  modal preview and Undo; exposing it would be unsafe.
- Open two-node Line: the current semantic/physical pipeline requires closed
  regions. The drawing tool therefore commits supported closed polygons only.

## Validation

- Snap architecture audit found and removed the hidden coupling where Smart
  Guides enabled geometry candidates even after their Snap types were disabled.
- Object Mode captures the nearest authored feature at mouse-down; Node Mode
  uses the grabbed authored node. Display bounds and handles are hit testing
  only and never enter the snap transform.
- Each frame uses immutable mouse-start/source-anchor data. Candidate families
  are generated independently and one solution wins: Geometry, then Grid, then
  free movement. Grid-only now quantizes the displaced authored anchor once,
  eliminating the former preview/commit double quantization.
- `last_snap_diagnostic` exposes debug-only source, winner, delta, Grid/Smart
  Guide application and final transform without adding permanent viewport UI.
- Snap architecture plus immediate SVG regressions: 83 passed.
- Full suite: 1,436 passed in 108.15s, exit code 0.
- No M15.8.3 implementation was started.
