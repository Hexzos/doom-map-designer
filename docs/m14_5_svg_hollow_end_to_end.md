# M14.5 — Production SVG to Hollow Physical World

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.5 closes the beta architectural loop through the real editor-facing path: a generic SVG is analyzed, resolved into persistent semantic objects, reviewed, previewed without mutation, committed through the existing hollow brush backend, selectively rebuilt, saved as a native `.dmd`, reopened without consulting the SVG, and exported to Doom 3 MAP.

The validation source contains Room A, one corridor, and Room B. It carries no DMD semantic metadata. Production inference resolves the three shapes, assigns Deck 1, and records stable SVG source IDs separately from persistent DMD semantic IDs. Authoring overrides retain those DMD IDs and participate in the normal undo/redo and revision system.

The final configuration is `HOLLOW`, Base Z `0`, clear height `128`, and structural thickness `16`. Assembly preview is translucent and non-mutating. Physical proposal uses the established room/corridor generator and M9 opening planner; it produces 20 convex brushes and two 128-unit passage records. Generated geometry has `GENERATED_PHYSICAL` provenance and locks its semantic owner.

Selective validation unlocks and resizes Room B by one 16-unit grid step. Dependency expansion includes the directly connected corridor but deliberately does not traverse through it into independent Room A. Room A's physical fingerprint is preserved; Room B changes; shared opening records remain current. Undo and redo cover semantic editing and transactional physical generation.

Artifacts:

- `tests/fixtures/legacy/svg/dmd_m14_5_hollow_validation.svg`
- `[historical local artifact; not distributed]`
- `[historical local artifact; not distributed]`
- `[historical local artifact; not distributed]`

# Historical generator is not distributed; use the maintained regression tests.
