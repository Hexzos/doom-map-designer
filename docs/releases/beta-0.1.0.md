# Beta 0.1.0

Released 2026-08-21.

Beta 0.1.0 completes the first production-capable SVG-to-Doom-3 architectural
pipeline. It promotes the M8 vertical/deck foundation and adds M9 opening
integration, M10 semantic SVG import, and M11 atomic physical construction.

## Highlights

- Parse real SVG geometry, transforms, and DMD semantic metadata into stable,
  source-addressable layout records.
- Resolve independent Deck, Base-Z, height, thickness, grid, semantic, and
  construction decisions without treating SVG appearance as brush behavior.
- Build closed ROOM and CORRIDOR regions through existing hollow-shell systems
  and STRUCTURAL_SOLID regions through solid extrusion.
- Discover compatible architectural contacts and commit approved wall openings
  transactionally through the M9 planning boundary.
- Export deterministic, editable id Tech 4 world-brush `.map` files with
  reproducible planning and build reports.

## Validation

The complete automated suite passes with 792 tests. The generated Beta
reference was opened and saved in DoomEdit and compiled with
`dmap test/dmd_m11_beta_reference`: 21 world brushes, 3 entities, 62 planes,
`.proc` and `.cm` output, and collision data were produced. No leak, fatal brush
error, or degenerate geometry failure was reported. The non-fatal messages
`Side stretch` and `WARNING: node without a volume` remain documented.

## Scope and known limits

This Beta is an architectural authoring backend and DoomEdit companion. It does
not include a GUI, arbitrary CAD Boolean operations, open-path wall authoring,
live SVG synchronization, runtime doors or movers, gameplay scripting, AAS
generation, a material browser, OBJ/prefab workflows, or terrain/generative
detail. Lift and moving-platform objects remain architectural scaffolds rather
than functional Doom 3 movers.

The next development phase may build on this stable authoring contract; this
release does not begin or claim M12 work.
