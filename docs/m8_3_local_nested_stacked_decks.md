# M8.3 Local, Nested and Stacked Deck Architecture

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.3 adds calculated relationships between `DeckRegion` bounds and separate,
explicit DMD authoring relationships. Neither layer participates in geometry
generation or changes the ordinary Doom 3 `.map` format.

## Geometric evidence

`relation_between()` derives current aggregate bounds on every call; results
are not cached. XY classification is `NONE`, `TOUCHING`, `PARTIAL`,
`CONTAINED`, or `IDENTICAL_OR_NEAR_IDENTICAL`. The reported overlap ratio is:

```text
rectangular intersection area / area of the smaller aggregate bounds
```

This is explicitly **BOUND_BASED** analysis. Aggregate rectangles can
overestimate overlap for irregular or disconnected footprints and are not
authoritative Deck geometry. The deterministic comparison tolerance is
`1e-6` DU; no coordinates are snapped.

Z classification is `ABOVE`, `BELOW`, `TOUCHING_Z`, or `OVERLAPPING_Z`.
`vertical_gap` is the non-negative distance between separated ranges and zero
for touching or overlap. Above/below results invert when query order is
reversed.

A `stack_candidate` means positive-area XY overlap plus vertically separated
or touching Z bounds. It is geometric evidence only: it never creates a
`DeckStack`, parent relationship, connection, staircase, or traversal claim.

## Explicit semantics

`DeckStack` groups stable Deck IDs. Tuple order is authoring/display order,
not physical Z order; actual vertical order must be calculated from bounds.
`DeckRelationshipModel` permits multiple independent local stacks and uses
single-stack ownership per Deck. Adding or reordering stack metadata never
rewrites member placement.

Optional semantic nesting is an explicit single-parent tree. Self-parenting,
direct cycles, and indirect cycles are rejected. Geometric containment never
creates parenthood, and semantic parenthood is allowed without exact geometric
containment. A large Exterior region may therefore span or contain a local
stack in XY without being inserted into that stack.

```text
DMD PROJECT

Exterior Region
┌───────────────────────────────────┐
│                                   │
│   Building A       Building B     │
│   ┌────────┐       ┌────────┐     │
│   │ Upper  │       │ Upper  │     │
│   ├────────┤       ├────────┤     │
│   │ Main   │       │ Main   │     │
│   └────────┘       └────────┘     │
└───────────────────────────────────┘
```

This is Exterior Region + Local Stack A + Local Stack B, not one global floor
array. Deck order never means `index * fixed height`.

## Separation and future use

XY overlap does not imply connectivity; above/below does not imply a
staircase. Doors, wall cutting, semantic connections, topology regeneration,
and Vertical Connectors remain separate. M8.4 can consume current bounds via
`relation_between`, `vertical_gap`, overlap evidence, `stack_candidates`, and
explicit `stack_of` queries without parsing brushes.

The demo writes geometry to
`[historical local artifact; not distributed]` and DMD-only semantics to a
separate deterministic JSON report. Future `.dmd` serialization can preserve
these stable IDs without coupling the domain objects to JSON. Future 3D/Brush
modes may visualize, inspect, or edit the metadata, but must use an explicit
transformation command if geometry is ever meant to move.
