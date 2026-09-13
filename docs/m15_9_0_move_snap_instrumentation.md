# M15.9.0 — SVG Move / Snap / Smart Guides instrumentation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Milestone boundary

- M15.8 packaged manual acceptance: PASS (reported by the user).
- M15.8 is COMPLETE and FROZEN.
- This phase adds observation only. It does not change snap tolerances, candidate ranking, geometry, or movement behavior.

## Captured runtime data

SVG object drag now exposes `last_move_observation` and records:

- mouse world and item-local coordinates;
- drag start, acquired anchor, anchor provenance and grab offset;
- authored moving/target vertices and edges;
- raw translation;
- every generated AutoSnap candidate and the winner;
- grid candidate source;
- applied preview translation and preview geometry;
- final committed geometry;
- post-snap correction and whether commit grid quantization was requested.

Brush drag records the equivalent available data, plus screen translation, viewport size, view projection, zoom-sensitive raw world translation, preview translation, grid quantization source, authored Brush topology, and committed physical bounds.

`SnapService` and `AutoSnapService` retain their last candidate-generation observation independently of a viewport.

## Observation A — Snap / Smart Guides

Status: **ROOT-CAUSE HYPOTHESIS CONFIRMED**.

`Graphics2DViewport._grabbed_source_anchor()` selects an authored vertex or finite-edge projection only when the mouse-down lies within the existing 8 px acquisition tolerance. For an interior click farther from the contour, it returns the arbitrary mouse world point and passes that point to `AutoSnapService` as `source_anchor`.

Consequently, candidate corrections are then calculated from the interior grab point rather than an authoritative authored contour feature. The trace explicitly classifies this as `INTERIOR_GRAB_POINT` and `authoritative_feature=False`.

This phase does not decide the replacement anchor policy and does not patch it.

## Observation B — apparent movement saturation

Status: **PARTIALLY LOCALIZED; NOT THE SAME ROOT CAUSE AS A**.

### SVG

Synthetic Qt mouse events producing translations thousands of world units larger than the source object remain linear. No clamp based on original coordinates, width, height, selection bounds, percentage, or normalized `-1..1` range was found in the SVG object-drag calculation.

The live path is still bounded by the mouse events delivered to `mouseMoveEvent`; therefore packaged observation at the OS/window boundary remains relevant. `QGraphicsScene` content bounds do not clamp the tested translation calculation.

### Brush

Brush object drag currently derives its live preview from `event.position() - drag_start_screen`. The preview applies that screen-pixel delta directly as a `QGraphicsItem` scene position. Commit separately divides the same screen delta by viewport zoom before converting it to a world-axis delta.

Thus:

- the drag can stop changing if no further pointer events/coordinates are delivered beyond the viewport boundary;
- preview and commit use different units whenever zoom is not 1;
- neither path contains an object-relative percentage clamp;
- numeric Inspector slider limits are not involved in mouse drag.

The instrumentation proves the unit discrepancy and event-range dependency. It does not yet change pointer capture/warping or coordinate conversion.

## Mode coverage

- Grid only
- Vertex only
- Edge only
- Midpoint only
- Intersection only
- Smart Guides / edge-edge only
- Grid + Vertex priority
- Snap disabled
- SVG large synthetic translation
- Brush zoom-sensitive translation
- SVG and Brush preview-to-commit observation

## Next decision gate

M15.9 behavior work should separately design and validate:

1. an authoritative contour-anchor policy for interior object grabs;
2. one world-coordinate Brush preview/commit transform path;
3. continued dragging beyond the viewport boundary or another explicit unbounded-pointer strategy;
4. symmetric documented world safety limits with explicit feedback, only if an actual engine limit is required.

No M16 work was started.
