# M14.12 — Physical Brush Editing, Safe Junction Cleanup & Merge

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.12 expands the committed Physical World editor without changing SVG or
Brush Proposal authority. Generated groups support multi-selection, drag move,
shared-pivot rotate, and resize/scale through viewport handles. Individual
brushes expose the same transforms only after granular unlock; floor and
ceiling components still require Advanced Unlock.

The Brush viewport displays eight screen-space resize handles and one rotation
handle in non-FREE views. Preview is temporary, Esc cancels it, and release
commits one undoable command. FREE remains a first-person noclip inspection
camera and never exposes geometry transform handles. MMB remains the unified
navigation button and RMB remains contextual, following the accepted M14.11 UX.

Group transforms use one combined pivot and include floor, ceiling and walls
despite their internal component locks. If a selected group participates in a
protected Room↔Corridor opening, every connected physical owner is
automatically included in the same transform command. This preserves exact
opening alignment instead of allowing one shell to overrun or detach from the
other. Shared or overlapping vector boundaries are normalized symmetrically to
one common edge before wall extrusion: both sides use the same rounded/snapped
coordinates, and no residual overlap brush is used to hide a mismatch. This is
a permanent Room↔Corridor wall-junction invariant; floors and ceilings are not
part of the opening cut. Individual wall transforms and deletion are conservatively blocked for
opening owners; disconnected unlocked walls remain directly editable.

## Conservative structural operations

`Cleanup Wall Junctions` is explicit and wall-only. It removes a wall brush
only when its complete volume is already contained by a compatible wall.
Material boundaries, ambiguous overlaps, and every owner participating in a
protected opening produce `SAFE_LIMITATION` diagnostics. Floors and ceilings
are excluded. Repeating cleanup is idempotent.

`Merge Selected Walls` requires exactly two individually selected and unlocked
wall brushes from one physical owner. Materials must match and the union must be
provably one axis-aligned convex solid. Non-convex, disconnected, protected
opening, floor/ceiling, material, and ownership cases are rejected without
mutation. Successful cleanup and merge store provenance, mark physical
divergence, persist through `.dmd`, and occupy one Undo entry.

Deletion of a generated child now enforces the same granular unlock contract.
Deleting an entire selected group remains the explicit group operation.

## Authority and validation

All operations mutate only `PhysicalWorld`. Semantic SVG objects and the
non-destructive Brush Proposal remain unchanged; rebuild continues to report
manual conflicts. Automated regression: **1140 passed**. The clean Windows GUI
build and packaged smoke test pass; the authoritative executable is
`dist/windows/DMD.dist/DMD.exe`.

Artifacts:

- `[historical local artifact; not distributed]`
- `[historical local artifact; not distributed]`
- `[historical local artifact; not distributed]`

## Historical Crash SVG Regression

The original `dmd_manual_test.svg` was supplied with SHA-256
`22a80e2d073f2f8d862fec0dbba572be754f0aac34ab8b488462ec8006d19b2a`.
Phase A uses the authoritative importer, editable semantic model, extrusion
proposal, physical commit and MAP exporter directly. It preserves all 13
closed vectors, including the transformed diagonal connector, modifies no XY
coordinates, resolves nine exact Room↔Corridor openings, and generates 13
physical objects / 162 validated brushes with zero escaped exceptions.

The general fixes admit validated `REVIEW_REQUIRED` affine shapes instead of
silently omitting them and add explicit, undoable STANDARD curve approximation
approval. The approximation records a 4 DU maximum chord error, 8 DU minimum
segment length and subdivision limits. No filename, coordinates or object IDs
are special-cased.

Current state:

```text
M14.12 CORE IMPLEMENTATION:
    COMPLETE

HISTORICAL CRASH SVG PHASE A:
    PASS

HISTORICAL CRASH SVG PHASE B:
    PASS — DOOMEDIT / DMAP / PROC / CM, 162 WORLD BRUSHES, NO LEAKS
    NON-FATAL WARNING — 2 BACKWARDS INPUT TRIANGLES

HISTORICAL CRASH SVG PHASE C:
    PENDING DMD.EXE USER REPRODUCTION
```

The dedicated MAP is
`[historical local artifact; not distributed]`. The
historical engine result is recorded separately in
`[historical local artifact; not distributed]`. Phase B
is accepted without leaks or fatal geometry errors; the two backwards-triangle
warnings remain visible and are not represented as a warning-free result.
M14.12 is not marked fully complete until the packaged GUI reproduction is
recorded. No release, tag, push, or M15 work is part of this milestone.
