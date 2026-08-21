# DMD Visual Semantic Profile v1

M7.4B adds an optional visual vocabulary for identifying import candidates. These colors are DMD profile conventions, not universal SVG semantics. They describe authoring intent and never bypass SVG suitability or geometry validation.

## Interpretation order

1. Element-level `data-dmd-*` metadata.
2. The configured `DMDVisualSemanticProfile`.
3. Geometry and containment context.
4. `REVIEW_REQUIRED` when intent remains ambiguous.

Explicit metadata remains authoritative. A conflicting color produces `VISUAL_SEMANTIC_CONFLICT`; it does not silently reinterpret the object. Stroke and fill are evaluated independently using their base style colors. Gradients, patterns, opacity compositing, and rendered appearance are outside v1.

## Default profile

| Base style | Candidate meaning |
|---|---|
| black stroke (`#000000`) | structural boundary |
| black fill (`#000000`) | Solid |
| red stroke (`#ff0000`) | opening/gap marker |
| red fill (`#ff0000`) | opening/gap region |
| cyan fill (`#00ffff`) | optional Room hint |
| blue (`#0066ff`) | Deck Region envelope |
| purple (`#8a2be2`) | stacked Deck Region envelope |

Equivalent short/long HEX and numeric or percentage `rgb()` forms normalize to one RGBA value. Applications can supply a different centralized profile; import code does not depend on scattered color literals.

## Authoring modes

- `DMD_TEMPLATE`: visual roles are intentional semantic candidates.
- `DMD_TEMPLATE_EXTENDED`: DMD conventions remain meaningful alongside custom geometry.
- `GENERIC_SVG`: colors are low-confidence hints only. A black illustration is not automatically converted into Solids.

The recommended workflow is `examples/svg/DMD_Example.svg` for the safest starting point, a DMD template extended with custom geometry for supported mixed authoring, and generic SVG with conservative review.

## Nested boundaries

Closed evaluated production boundaries are classified as `DISJOINT`, `CONTAINED`, `TOUCHING`, `SHARED_BOUNDARY`, `INTERSECTING`, or `IDENTICAL`. Containment forms a depth-limited tree and supports multiple children and nested descendants. Parametric source identity remains owned by the imported boundary while evaluated topology supplies robust spatial tests.

Two stroke-only nested outlines remain `NESTED_STRUCTURAL_BOUNDARY` and require review unless metadata resolves their meaning. An explicit `data-dmd-type="hole"` becomes a `HOLE_CANDIDATE`; it is not subtracted. A contained black-filled shape can become a separate `SOLID_CANDIDATE`. Red open geometry becomes an opening marker candidate and must not be repaired as an accidental gap.

## Deck Region hints

`data-dmd-type="deck-region"` declares an organizational 2D envelope. `data-dmd-name` (or the SVG ID) names it, optional `data-dmd-stack="true"` preserves a stack hint, and optional `data-dmd-deck-index` preserves an ordering hint. Envelopes never generate Walls, Floors, Ceilings, or Solids.

An object's `data-dmd-deck` is authoritative. Otherwise, a single containing envelope may provide an assignment candidate. Competing envelopes or partial containment require review and never clip geometry. Deck envelopes may overlap or contain one another; SVG canvas position does not imply vertical order.

M7.4B does not create runtime Decks, assign `base_z`/`top_z`/height, extrude Deck regions, subtract holes, or create Doors. Those remain later-stage resolutions.
