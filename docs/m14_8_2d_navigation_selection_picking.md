# M14.8 — 2D Navigation, Selection, and Layered Picking

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.8 extends the post-Beta-0.2.0 SVG Workspace. It does not modify the
published `beta-0.2.0` tag, change physical geometry, or begin M14.9.

## Navigation contract

- Middle-mouse drag pans the 2D camera.
- Mouse-wheel zoom is centered on the cursor and bounded to `0.02–100x`.
- `Home` performs Frame All.
- `F` performs Frame Selection; with no selection it falls back to Frame All.
- A successful SVG import performs Frame All once. Later edits and selection
  changes never reframe automatically.

Navigation changes presentation state only. It does not dirty the document,
append undo commands, change semantic IDs or geometry, or rebuild Physical
World data. Navigation-profile preferences remain stored, but profile-specific
viewport binding remapping is not yet connected; the bindings above are the
current authoritative SVG Workspace bindings. Space-drag panning is deferred
because Space already participates in editor tool interaction.

## Selection contract

A click replaces selection, while Shift-click toggles the picked object.
`Ctrl+A` selects every visible/selectable semantic object and `Esc` cancels an
active transient interaction or clears selection. Empty drag creates a box
selection whose rectangle intersects object bounds; Shift-box toggles the
intersecting objects. Authoring-locked and physically committed objects remain
selectable and inspectable even though their editing commands remain guarded.

Selection is still owned by `SelectionService`, preserving viewport, project
tree, and inspector synchronization. A click without a real drag does not add a
zero-distance move command, and Escape restores transient display positions.
Selection and pick-cycle state are editor-only and are not serialized.

## Layered picking contract

Picking is evaluated in screen space with a six-pixel boundary tolerance, so
the effective target does not vary with zoom. The candidate stack is ordered
deterministically by hit kind (interior before tolerance-only boundary), then
front-to-back render order, then stable semantic ID. Hidden or non-selectable
entries are excluded.

Double-click cycles through all candidates under the cursor and wraps. The
cycle resets when the candidate set changes, the cursor moves more than eight
pixels, the project or workspace changes, or editing mode changes. The status
bar reports the selected stable ID and its position in the candidate stack.
Hover highlighting is optional and is not part of this checkpoint.

## Snap audit

| Capability | M14.8 status | Evidence |
|---|---|---|
| Grid | Implemented | All `256, 128, 64, 32, 16, 8, 4, 2, 1` grid levels and point snapping are active. |
| Vertex | Partial | Deterministic `nearest_vertex` exists, but viewport edit gestures do not invoke it. |
| Edge | Not implemented | No nearest-edge viewport snap path exists. |
| Midpoint | Not implemented | No midpoint candidate provider exists. |
| Intersection | Not implemented | No intersection candidate provider exists. |
| Angle | Not implemented in viewport | `snap_angle` exists as a service helper but is not wired to an SVG viewport gesture. |

This table audits ordinary edit snapping. M14.7 **Snap Connection** is a
separate explicit, undoable topological command and must not be confused with
general cursor snapping.

## Validation

The focused M14.8 suite contains 7 tests and the full suite passes with 1046
tests. It covers deterministic overlapping hits, screen-space tolerance,
shared-boundary cycling and wrap, zoom anchoring and bounds, Frame Selection
fallback, selecting locked/committed objects, and presentation-only mutation
safety. No engine subsystem changed, so DoomEdit/`dmap` validation is not
required for this milestone. Native packaged GUI review remains a manual gate.
