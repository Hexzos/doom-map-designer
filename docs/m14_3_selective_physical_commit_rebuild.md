# M14.3 — Selective Physical Commit and Rebuild

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.3 connects semantic authoring to the existing Room, Corridor, Solid, hollow-shell,
convex-decomposition, and Doom 3 MAP backends. It does not introduce a second extrusion
implementation or Brush editing.

## Proposal and transaction boundary

`PhysicalCommitService.propose` creates transient `BrushProposal` units. Assembly can show
Semantic Preview or Brush Proposal, including NEW, REPLACED, WARNING, BLOCKED, and
PRESERVED labels. Proposal construction deep-compares Physical World state and never
commits automatically. Switching SVG, Assembly, Brush, or 3D workspaces is also read-only.

An explicit Generate/Rebuild command stages the complete project, generates every requested
unit, validates safety, seal status, conflicts, IDs, provenance, and the native project, and
then atomically replaces project state. Any blocked unit or manual conflict rejects the
whole transaction. One undo restores Physical World, revisions, locks, and provenance;
redo restores the deterministic committed state.

Scopes are Selected (expanded for structural dependencies), Affected, Ready Objects,
Entire Import, and All. Relationship analysis never infers dependencies from proximity or
same XY. Partial commits do not freeze the whole import.

## Ownership, revisions, and preservation

Generated group IDs are deterministic: `physical:generated:<semantic-id>`. Rebuilt units
retain that group ID; unrelated IDs are never regenerated. Provenance records semantic,
source, source-object, import, rebuild-unit, Deck, construction, Base Z, and authoring
revision. Successful commit sets `physical_revision` to `authoring_revision` and locks only
committed semantic objects. Unlocking and editing increments authoring revision without
touching Physical World, producing `PHYSICAL_STALE` until explicit rebuild.

`physical_fingerprint` hashes canonical IDs, ownership, properties, materials, and plane
equations. Selective rebuild tests fingerprints outside the computed scope, including Deck
2 and unrelated `MANUAL_PHYSICAL` geometry. A manual object explicitly associated with an
affected semantic ID produces `REBUILD_CONFLICT`; it is never silently deleted. Location
Zones retain semantic membership and therefore survive physical replacement.

## Safety and limitations

SVG validity, Assembly readiness, Brush Safety, seal status, construction, Deck, Z, Height,
Thickness, and dependencies gate commit. Parametric corner Radius remains authoring-valid
but physical commit is blocked until an explicit approximation path exists—there is no
silent curve loss. Openings remain dependency intent in this reference; runtime doors,
functional connectors, materials UX, lighting, procedural structures, and Brush editing are
outside M14.3.

## Engine checkpoint

The developer validated the final MAP in DoomEdit and Doom 3 `dmap`. DoomEdit loaded and
saved it successfully. `dmap` processed 27 world brushes, 3 entities, 114 planes, no
areaportals, and bounds `(-16, -16, -16)` to `(736, 272, 432)`. It generated both `.proc`
and `.cm`; collision loaded successfully with 1 model, 27 brushes, 93 polygons, and 24 KB
reported memory. No leak, degenerate-brush error, invalid plane, or fatal geometry error
was reported. AAS was not required because the map contains no relevant actors.

`node without a volume` appeared in its previously observed non-fatal form, followed by
successful BSP, output, and collision generation. DoomEdit also warned that `_emptyname`
has no image. This is a non-fatal placeholder-material warning consistent with M14.3's
explicit decision not to introduce final material assignment; it does not invalidate the
physical geometry checkpoint.
