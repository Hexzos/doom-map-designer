# M14.2 — Authoring Safety Foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M14.2 adds selective authoring locks, explicit semantic/physical revision tracking,
relationship-driven rebuild planning, conservative Brush and seal-safety analysis,
and logical Location Zones. These systems operate on authoritative semantic state and
do not generate, replace, or mutate physical brushes.

## Lock and revision contract

Committed imports are locked by default. An explicit `authoring_locked: false` override
allows advanced editing; lock/unlock itself does not change the authoring revision.
Geometry and brush-relevant semantic edits increment `authoring_revision` exactly once.
`physical_revision` records the semantic revision represented by generated output;
missing, matching, and mismatching values derive `NOT_GENERATED`, `CURRENT`, and
`PHYSICAL_STALE` respectively.

## Rebuild and safety contract

Rebuild propagation uses only persistent semantic relationships—never spatial proximity.
Planning supports selected-only, affected, and all scopes and returns logical rebuild
units without changing `physical_world`. Brush Safety reuses the validated footprint,
complexity, hollow-feasibility, and convex-decomposition foundations. Unsupported or
invalid geometry is blocked; fine-grid, decomposition, and curve cases are surfaced as
reviewable warnings. Seal Safety reports continuity and explicit leak risk conservatively;
it does not claim an engine-confirmed leak.

## Location Zones

Locations are named logical collections of semantic object IDs. They do not alter Deck,
semantic type, transform, geometry, or physical output. They persist in the owned
`org.doom-map-designer.locations-v1` extension, retaining DMD v1 compatibility and unknown
extension round trips. Missing members remain diagnosable after object deletion.

## Manual checkpoint

Open the M14 reference project, select the Room, lock it, confirm edits are disabled,
unlock it, change geometry or Height, and confirm the revision/status changes. Create a
Location from the selection and confirm it appears under Locations. Review Brush and Seal
status in the Inspector. Save/reopen and confirm locks, revisions, and Locations persist.
No MAP export, `dmap`, or physical generation is part of this checkpoint.
