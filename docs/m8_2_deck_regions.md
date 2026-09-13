# M8.2 Deck Regions

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

A `DeckRegion` is a DMD authoring concept that gives architectural objects a
stable organizational identity. Doom 3 has no Deck semantic, so exported
`.map` files contain only the final brush and patch geometry.

A Deck is not a floor number, uniform Z plane, common footprint, shared Height
Profile, global ceiling, or statement of connectivity. Objects retain their
own absolute `base_z`, `clear_height`, and structural thickness. Consequently,
objects in one Deck may have different Z positions and heights, while objects
in different Decks may occupy the same Z.

```text
Deck_Main
├── Room_A       base_z=0    clear_height=160
├── Corridor_A   base_z=0    clear_height=144
└── Room_B       base_z=16   clear_height=192

Deck_Upper
├── Room_C       base_z=256  clear_height=160
└── Room_D       base_z=320  clear_height=128
```

Deck therefore does not mean a uniform floor plane.

## Domain contract

- `DeckRegion.id` is the stable membership key; `name` is independently
  editable display text.
- Membership is explicit through the object's single `deck_id`. Coordinates
  are never used to infer it, and membership does not imply connectivity.
- Objects without Deck metadata are queried as members of the implicit,
  immutable `default` Deck. Existing generation therefore remains compatible.
- `Level.assign_to_deck()` validates the target and changes only `deck_id`; it
  cannot alter Z, height, thickness, XY geometry, or generated brushes.
- `Level.remove_deck()` refuses to remove the default Deck or any non-empty
  Deck. Members are never orphaned silently.
- `members_of`, `deck_of`, `objects_by_type`, and `deck_bounds` provide the
  minimal query surface. Aggregate bounds are derived diagnostics, not
  containment truth.
- `validate_deck_membership()` rejects unknown references and duplicate object
  instances. Duplicate Deck IDs are rejected at Level construction/addition.

`reference_z` is optional authoring metadata only. It never overrides or
derives member `base_z`; an object assigned to a `DeckRegion` still requires an
explicit Z. `display_order`, when present, is UI ordering and says nothing
about physical vertical order.

The older `Deck`/relative-offset path remains available solely for backward
compatibility with validated projects. New M8.2 authoring uses `DeckRegion`
with absolute object Z, avoiding independently editable absolute and relative
sources.

## Serialization and import readiness

The domain shape can later serialize Deck IDs, names, and member IDs without
coupling classes to JSON. The M8.2 demo writes a separate analytical JSON
report to demonstrate that boundary. SVG import remains unchanged: existing
SVG objects continue using its established default Deck behavior. Future SVG
wrappers, grouping metadata, and reference-Z intent are deferred.

## M8.3 readiness

Stable IDs and single object-owned membership can support later XY overlap,
nested/local stack relationships, irregular footprints, and large regions
spanning smaller regions without redesigning membership. M8.2 intentionally
defines none of those spatial relationships, performs no stack inference, and
implements no connectors or parent/child hierarchy.
