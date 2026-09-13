# M12 Native Project Core and `.dmd` Format V1

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M12 defines the authoritative editable Doom Map Designer document. A `.dmd`
file is a deterministic, human-inspectable JSON document with format version
`1`; that format version is independent from the DMD application version.

## Native operations and interchange operations

`New`, `Open`, `Save`, and `Save As` operate only on native `.dmd` projects.
`Import` accepts interchange sources such as SVG; `Export` produces interchange
outputs such as Doom 3 `.map`. Opening an SVG/MAP/OBJ is not project loading,
and saving a project never silently exports a map.

```text
SVG source --Import--> Import Session --Preview--> Semantic decisions
                                |                       |
                                +-------Commit----------+
                                            |
                                            v
                                      Physical World
                                       /          \
                              future Brush Mode  future 3D Mode

Native .dmd <----------- Open / Save / Save As -------- DMDProject
Physical World ---------------- Export ----------------> Doom 3 .map
```

## Project structure

The root contains `format`, `project`, `coordinate_system`,
`authoring_profile`, `sources`, `imports`, `decks`, `semantic_world`,
`physical_world`, `materials`, optional `editor_state`, and `extensions`.
Persistent IDs—not names or list positions—own relationships. IDs are created
with the object/import and survive any number of saves, loads, renames, and
Save As operations.

Decks reuse the existing `Deck` and `DeckRegion` contracts. Deck identity is
never inferred from Z. One source may contribute objects to several Decks and
several sources may contribute to one Deck. Source records separately retain a
DMD source ID, source path, source object IDs, content identity, and provenance.
Missing external files are authoring diagnostics; committed physical brushes
remain loadable and authoritative.

The coordinate-system block records project and source orientation and units.
Each Import Session owns an explicit persistent translation, rotation, and
scale. Source-local geometry is not destructively rewritten merely to express
placement.

## Import Sessions and Assembly Preview

The compact lifecycle is `IMPORTED → RESOLVED → PREVIEW → COMMITTED`. Only the
next transition is legal. A committed session is frozen: normal mutation or
return to an editable state is rejected, and external SVG changes never
regenerate its brushes. A committed world may coexist with any number of new,
independently editable imports.

Assembly Preview is derived from persisted source, transform, Deck, height,
thickness, Z, and construction decisions. Preview does not serialize meshes or
mutate the Physical World. Commit delegates to the M10 importer, M8.5 Deck
planning, M11 AUTO/HOLLOW/SOLID construction, and M9 openings. Work is staged
on a copy and swapped only after generation and integrity validation succeed.
Failures leave the original Physical World and lifecycle unchanged.

The Semantic World preserves architectural intent and generated-object
provenance. The Physical World persists actual brush planes, materials, M9
opening records, and future-safe physical extensions. Physical geometry is
authoritative after commit; provenance is for inspection, not permission for
automatic regeneration. Future Brush and 3D modes therefore share this one
Physical World rather than synchronizing duplicate copies.

## Persisted versus derived data

Designer decisions, identities, relationships, transforms, Deck/Z placement,
construction choices, source provenance, committed brushes, openings,
material references, and extension payloads persist. Preview meshes,
diagnostics, source availability, thumbnails, indexes, collision warnings, and
viewport caches are derived.

Existing brush material names and plane geometry round-trip exactly. The
`materials` section provides a stable boundary for future library
configuration, while per-physical-object properties can preserve mapping data.
A material is an idTech4 shader identity, not an image filename. M12 does not
scan libraries or implement a Material Browser.

## Persistence, validation, and compatibility

Serialization uses sorted JSON keys, stable collection ordering, UTF-8, and no
save-time timestamps. NaN and infinities are rejected. Loading validates root
structure, format type/version, enums, IDs, references, Deck membership,
transforms, provenance, and brush planes before returning an authoritative
project. It parses data only: no pickle, eval, dynamic import, or project code
execution is used.

Save writes a temporary sibling, flushes it, and atomically replaces the
destination. A failed replacement preserves the prior file and removes the
temporary file. Save As changes the document path, not project identity.

`migrate_document()` is the explicit future schema migration boundary. V1
rejects unsupported older or newer core versions rather than guessing. Unknown
plugin/vendor payloads belong below `extensions` and round-trip without
interpretation; this does not promise support for unknown future core formats.

## Reference and known limits

[`dmd_m12_reference.dmd`](../tests/fixtures/legacy/projects/dmd_m12_reference.dmd) is
generated by the production APIs from the Beta SVG reference. Its deterministic
inspection report is
`dmd_m12_project_core.json` (historical local report; not distributed).

M12 is headless and does not add GUI/viewports, live SVG synchronization,
MAP/OBJ import, SVG/OBJ export, a Material Browser, autosave scheduling,
undo/redo, runtime movers, gameplay scripting, AAS, automatic visportals,
advanced CSG, or new structural/detail generators. It does not change brush
generation, Hollow/opening topology, or `.map` serialization.
