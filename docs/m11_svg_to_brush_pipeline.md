# M11 SVG-to-Brush Pipeline

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M11 closes the Alpha backend workflow: a real SVG is parsed by M10, interpreted
into IncomingLayouts and DeckImportPlans, resolved into construction plans,
built through existing Hollow/Solid systems, connected through M9 opening
plans, and exported through the existing Doom 3 serializer.

## Construction semantics

SVG appearance and DMD construction are independent. Fill may suggest ROOM or
CORRIDOR, but does not mean SOLID; stroke does not mean HOLLOW; stroke-width
does not set structural thickness. Construction uses
`data-dmd-construction="auto|hollow|solid"` or an API override. Precedence is
user override, valid metadata, semantic default, profile default, safe
fallback. ROOM and CORRIDOR AUTO resolve HOLLOW. A STRUCTURAL_SOLID resolves
SOLID. Provenance remains separate from semantic provenance.

Only closed, finite, valid regions reach construction. Open paths remain
blocking/non-extrudable and are reserved for future trajectory authoring.
Height, thickness, grid, Deck identity, and Base Z remain independent. M8.5
owns Deck/Z decisions and current profiles own height/thickness/grid guidance.

## Planning and physical commit

Construction analysis is non-mutating. A PhysicalBuildPlan records stable
source identity, semantic object, mode/provenance, footprint, Deck, Z extents,
height, thickness, grid guidance, operation, predicted brush count, and
diagnostics. HOLLOW delegates to existing Room/Corridor shell generation;
SOLID delegates to existing Solid extrusion.

Commit stages the complete import in a cloned Level, applies M10 duplicate
protection, resolves deterministic Room/Corridor contacts into M9
OpeningPlans, validates/reconstructs walls, and swaps state only after every
operation succeeds. SVG overlap never directly executes CSG. Connector
reservations remain metadata and floating stairs/runtime mover boundaries are
unchanged.

The authoritative build order is semantics, Deck placement, structural object
creation, local relationship discovery, approved opening commit, brush
validation, then `.map` export. The same SVG/settings produce byte-equivalent
reports and map output.

## Beta reference and manual gate

[`dmd_beta_reference.svg`](../tests/fixtures/legacy/svg/dmd_beta_reference.svg) contains two
Rooms, one Corridor, two physical passages, and one non-rectangular structural
Solid. Room A and the Corridor demonstrate AUTO→HOLLOW; Room B uses explicit
HOLLOW and a custom height; the Solid uses explicit SOLID.

Final engine validation passed on 2026-08-21 after opening/saving
`dmd_m11_beta_reference.map` in DoomEdit and running
`dmap test/dmd_m11_beta_reference`. The compiler recognized 21 world brushes
and 3 entities, emitted `.proc` and `.cm` output plus collision data, and
reported no leak, fatal brush error, or degenerate failure. `Side stretch` and
`WARNING: node without a volume` were observed as non-fatal editor/compiler
messages and did not prevent successful output.

Known limits: no GUI, open-path wall authoring, arbitrary CAD Booleans, live
SVG synchronization, runtime doors/movers, AAS generation, material browser,
OBJ/prefab workflow, or terrain/generative detail.
