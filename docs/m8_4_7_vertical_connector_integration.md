# M8.4.7 — Vertical Connector Integration & Final Validation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.4.7 integrates the complete M8.4 vertical-authoring foundation without introducing a new connector architecture. The deterministic demonstration places Straight Staircase, Composite Staircase, three-stop Lift/Shaft, and MovingPlatform semantics in one compact sealed architectural environment with Lower, Middle, and Upper local Deck regions.

The final M8.4 stair adjustment materializes flights as uniform-thickness
floating treads. Staircases conceptually connect candidate walkable surfaces;
they no longer imply a filled structural mass between Deck elevations. Physical
tread brushes and full semantic occupancy volumes remain separate.

```text
DECKS
  |-- ANCHORS
  `-- HOSTS
         |
         v
 VERTICAL CONNECTOR
         |
   +-----+---------+----------+
   |     |         |          |
Straight Composite Lift/    Platform
 Stair    Stair    Shaft      Space
   |       |         |          |
   +-------+---------+----------+
                   |
                   v
            STATIC GEOMETRY
                   +
            RESERVED SPACE
                   |
                   v
            M8.4.6 VALIDATION
                   |
                   v
                 .map
                   |
                   v
                DoomEdit
```

## Integrated architecture

Decks remain DMD-only local semantic regions, not Doom 3 floor entities. The demo gives them distinct reference-Z contexts and an explicitly authored `DeckStack`; spatial relationships remain contextual rather than inferred. Local structural pads make the lower/middle/upper contexts and MovingPlatform access region visible without treating Decks as map-wide slabs.

The straight staircase connects Lower to Middle. The L-shaped composite staircase connects Middle to Upper through two flights and a landing. The axis-aligned Lift/Shaft spans all three elevations and previews its static platform at the middle stop. The MovingPlatform defines Lower/Middle positions, a vertical vector, and swept space while exporting only its lower static preview.

Connector hosts use existing anchor host IDs and pass M8.4.6 bound-based existence, Deck, and boundary checks. Stair occupancy, lift clear space, and moving-platform swept space remain analytical reserved volumes. They are never emitted as blocking solids. Project validation runs before export and rejects any integration containing errors.

## Product and runtime boundary

The authoritative workflow remains `SVG Mode → Brush Mode → 3D Mode → .map → DoomEdit`. Brush Mode will eventually own structural realization and editing; a future SnapMap-like 3D Mode can place and edit semantic Staircase, LiftSpace, PlatformSpace, prefab, and detail objects. Neither UI is implemented here.

DMD exports ordinary idTech4 brush architecture. Doom 3 `.map` does not preserve every DMD semantic object; the debug JSON demonstrates the intended semantic distinction. A future editable `.dmd` project format will sit between SVG and authoring modes, but serialization is not implemented.

Lift and MovingPlatform scaffolds are deliberately static. There are no runtime movers, scripts, triggers, functional elevators/platforms/doors, DoorOpening, automatic wall/floor opening solver, gameplay/AAS guarantees, GUI, Material Browser, or new CSG. Bounds validation remains conservative. `_emptyname`, the repository's neutral exporter material, avoids relying on unverified decorative paths.

The generated `.map` is the mandatory DoomEdit/dmap handoff artifact. M8.4 is complete only after DoomEdit load/save, orthographic and 3D visual review, successful `dmap`, `.proc`/`.cm` generation, and confirmation of no leak or fatal brush errors.
