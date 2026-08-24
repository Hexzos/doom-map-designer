# M14.5 — Production SVG to Hollow Physical World

M14.5 closes the beta architectural loop through the real editor-facing path: a generic SVG is analyzed, resolved into persistent semantic objects, reviewed, previewed without mutation, committed through the existing hollow brush backend, selectively rebuilt, saved as a native `.dmd`, reopened without consulting the SVG, and exported to Doom 3 MAP.

The validation source contains Room A, one corridor, and Room B. It carries no DMD semantic metadata. Production inference resolves the three shapes, assigns Deck 1, and records stable SVG source IDs separately from persistent DMD semantic IDs. Authoring overrides retain those DMD IDs and participate in the normal undo/redo and revision system.

The final configuration is `HOLLOW`, Base Z `0`, clear height `128`, and structural thickness `16`. Assembly preview is translucent and non-mutating. Physical proposal uses the established room/corridor generator and M9 opening planner; it produces 20 convex brushes and two 128-unit passage records. Generated geometry has `GENERATED_PHYSICAL` provenance and locks its semantic owner.

Selective validation unlocks and resizes Room B by one 16-unit grid step. Dependency expansion includes the directly connected corridor but deliberately does not traverse through it into independent Room A. Room A's physical fingerprint is preserved; Room B changes; shared opening records remain current. Undo and redo cover semantic editing and transactional physical generation.

Artifacts:

- `examples/svg/dmd_m14_5_hollow_validation.svg`
- `examples/projects/dmd_m14_5_svg_hollow_validation.dmd`
- `examples/generated/dmd_m14_5_svg_hollow_validation.map`
- `examples/generated/dmd_m14_5_svg_hollow_validation.json`

Run `python examples/generate_m14_5_report.py` to reproduce the native project, final MAP, and report. The final MAP was loaded and saved in DoomEdit and compiled successfully with `dmap dmd_m14_5_svg_hollow_validation`: 18 world brushes, 3 entities, 46 planes, generated `.proc` and `.cm`, and matching bounds `(16, 64, -16)` through `(384, 1008, 144)`. The `node without a volume` warning is the established non-fatal warning for this intentionally open validation fixture; there were no leak, degenerate-brush, or fatal geometry errors. AAS generation is not required because the map contains no AAS-using entities.
