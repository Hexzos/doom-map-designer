# Testing and validation

Methodology for Beta 0.2.5 (internal M15.10), not an archive of raw research or
a claim that every workflow has completed manual acceptance.

## Why validation matters

A plausible viewport image does not prove valid geometry, correct ownership,
exact movement, mapping or engine sealing. These concerns need separate evidence.

## SVG and semantic workflows

Tests cover import, source preservation, semantic identity, Deck membership,
preview/commit agreement, persistence and independent Undo transactions. A later
drag must start from current geometry, not a preceding gesture's snapshot.

## DoomEdit Grid references

The [Grid 8](../tests/reference_maps/doomedit_grid8_reference.map) and
[Grid 16](../tests/reference_maps/doomedit_grid16_reference.map) MAPs were authored
externally in DoomEdit. Do not regenerate them to match DMD. Reference comparisons
consider physical planes, world zero and both positive and negative coordinates.

## Grid-only snapping

Runtime Snap means Grid only; disabling it permits free movement. Zoom does not
select a smaller Grid. AutoSnap/Smart Guides are inactive; older tests and design
records do not imply current UI support.

## 2.5D and Brush geometry

Regressions exercise proposals, component roles, connections, physical generation,
transforms, source traceability and canonical export. Preview remains
non-destructive and accepted operations have coherent Undo boundaries.

## Brush Safety

Finite planes, convexity and supported construction are checked before commit.
Those checks do not prove Boolean correctness or enclosure sealing. Engine
validation remains necessary for leaks, collision and gameplay suitability.

## Materials and runtime

Synthetic declarations/images test VFS precedence, previews, identity, coverage
categories and per-face mapping/persistence. Perforated materials can appear
solid in a preview without sealing the engine map. Opaque coverage is not a
geometric seal certificate.

## Technical placement

Tests cover supported entity creation, selection, transforms and Undo. The
publication pass is not a complete manual Player Spawn drag/drop, Point Light,
Projected Light or Visportal acceptance campaign.

## CSG evaluation findings

Authored Polygon/Polyline → CSG is **not implemented in Beta 0.2.5**.
The postponed M15.11 evaluation identified non-axis Boolean correctness and
unselected-sibling preservation work in the physical CSG path. Establish correct
single-Brush operations before authored-guide/multi-target integration.
Corner Radius is experimental, with no implied CSG compatibility.

## Automated-suite evolution

Coverage expanded with authoring, materials and interaction work. On 2026-09-12,
the isolated public selection passed 1571 tests in 272.61 seconds without
proprietary game data or private research directories. This is a dated result,
not a permanent test-count promise.

## Packaged runtime checks

The packaged smoke passed project load/save interoperability with the relocated
public fixture. This is distinct from interactive mouse/keyboard/dock acceptance
and a fresh DoomEdit/dmap run. Engine checks separately require expected
BSP/collision outputs and review of leaks, degenerates and fatal errors.

## Current testing philosophy

Run `python -m pytest -q` after installing development dependencies. Preserve
canonical synthetic/user-authored fixtures rather than every experiment.
Historical contract snapshots are not current engine-validation certificates.
`tests/support` contains only construction helpers required by tests.

The source-selection tool can export an isolated review copy without Git history.
Passing tests is separate from license/provenance approval and manual acceptance.
