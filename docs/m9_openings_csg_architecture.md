# M9 Openings, Horizontal Connectivity, and Architectural CSG

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M9 establishes a GUI- and source-independent backend for horizontal
architectural connections. Its authoritative sequence is OpeningIntent ->
OpeningCandidate -> OpeningPlan -> validation -> explicit commit. Candidate
discovery and planning never mutate geometry. SVG overlap is evidence for a
reviewable candidate, not permission to perform CSG.

## Opening domain

OpeningIntent can be created by tests, API callers, future GUI tools, future
procedural systems, or a future SVG interpreter. It contains no SVG XML or GUI
types. PASSAGE, DOOR_SPACE, WINDOW_SPACE, and CUSTOM are architectural
semantics. DoorSpace is clearance for future authoring; it is not a Doom 3
Door and creates no entity, model, script, trigger, or runtime behavior.

OpeningCandidate identifies concrete local regions, their spatial relationship,
shared boundary, available width and vertical interval, orientation, affected
wall ownership, confidence, and diagnostics. AUTO only discovers candidates.
OpeningPlan resolves dimensions and cut volume and is VALID, AMBIGUOUS, or
BLOCKED. Ambiguous plans require review and blocked plans cannot commit.

Deck IDs, Base Z, clear heights, wall thickness, opening dimensions, and grid
remain independent. Connections use the actual shared vertical interval and
cannot cut a different Deck merely because XY overlaps. Axis-aligned legacy
walls are supported; unsafe curved/parametric reconstruction is explicitly
blocked.

## Controlled structural CSG

M9 exposes operation, mode, cut volume, result status, removed target,
replacement brushes, diagnostics, and topology summary without exposing a
third-party polygon library. The operation vocabulary reserves SUBTRACT,
UNION, INTERSECT, and CLIP, while M9 production behavior is controlled
rectangular SUBTRACT in STRUCTURAL_CSG mode.

A wall is reconstructed into deterministic convex LEFT, RIGHT, TOP, and where
needed BOTTOM pieces. Zero-volume pieces are omitted. Door-space cuts reaching
the floor have no BOTTOM piece; window-space cuts retain it. Corner clearance,
minimum fragment size, wall bounds, shared height, Deck isolation, and
same-wall conflicts are validated. Multiple separated openings can be
reconstructed deterministically; overlaps and inadequate separators are not
silently merged.

Commit is transactional: replacements are built and validated before Room
opening state changes. A failed reconstruction leaves the original wall
intact. The Room owns the wall cut in the primary Room-to-open-ended-Corridor
case, avoiding a duplicate coincident Corridor cap cut. Room-to-Room ownership
identifies both facing walls. Corridor-to-Corridor contact is represented as a
semantic foundation; generalized junction reconstruction is deferred.

STRUCTURAL_CSG prioritizes convexity, sealing, grid safety, minimum fragments,
and deterministic brush order. DETAIL_CSG remains a distinct future mode.
Brush Mode and 3D Mode should eventually call this shared backend rather than
implement separate Boolean engines.

## Future SVG and UI contract

Future SVG interpretation authority remains: explicit DMD metadata,
recognized grouping, semantic color, geometric/topological inference, user
review, then safe AUTO fallback. Generic valid SVG remains eligible for
interpretation without DMD metadata. Overlap follows spatial evidence ->
candidate -> plan -> validation -> explicit/safe commit.

A future GUI can inspect source/target, suggestion, dimensions, confidence,
diagnostics, cut volume, and replacement preview, then Accept, Edit, Ignore, or
Auto. M9 imports no GUI framework. DoomEdit remains responsible for functional
doors, gameplay entities, scripts, movers, AI, AAS, and final engine work.

## Current limits

Opening reconstruction is rectangular and axis-aligned. Curved opening cuts,
arbitrary CAD Booleans, frames, glass, runtime doors, general CSG UI, and
automatic SVG classification are outside M9. Corridor-to-Corridor physical
junction reconstruction remains foundation-only.
