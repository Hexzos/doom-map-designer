# M8.1.3 Height Profiles

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

A Height Profile is reusable DMD authoring guidance for **clear interior
height**: the distance from the finished floor plane to the finished ceiling
plane. It contains no absolute placement. Each Room or Corridor still owns its
local `base_z` through the M8.0 vertical architecture.

```text
Built-in profile ----\
                      resolve_height -> numeric clear_height
Custom height -------/                         |
                                               v
                                  M8.0 VerticalParameters
                                               |
                                      brushes and patches
```

## Production model

`HeightProfile` contains only `id` and `clear_height`. Built-in definitions are
immutable and live in one production registry. `BuiltInHeight` retains a
profile reference suitable for future project serialization;
`CustomHeight` retains an arbitrary validated value. Resolution is explicit
and deterministic. Unknown profiles raise an error; M8.1.4 will own editable
overrides and safe fallback behavior.

The built-in Doom 3 measured-height guidance is:

- `doom3_128` — 128 DU
- `doom3_144` — 144 DU
- `doom3_160` — 160 DU
- `doom3_192` — 192 DU
- `doom3_256` — 256 DU

These are recurring measured values and DMD authoring choices—not engine
requirements, gameplay requirements, universal room modules, or official
standards. Custom values such as 176, 208, 224, and 320 DU remain first-class.

## Vertical semantics

For `base_z = 256` and `doom3_160`, the clear ceiling is 416. The same profile
at `base_z = 0` has a clear ceiling of 160. Floor, ceiling, and wall thickness
remain independent. Floor structure extends below `base_z`; ceiling structure
extends above `base_z + clear_height`; neither changes clear height.

Existing numeric `height` callers, SVG defaults, extrusion, and map output are
unchanged. Room and Corridor additionally accept a built-in profile ID,
`BuiltInHeight`, `CustomHeight`, or `HeightProfile`; they resolve it once and
then use the existing M8.0 geometry path. Curved M7.7 hybrid geometry therefore
continues to use structural brushes plus visual patches at the resolved local
planes.

## Grid and future architecture

M8.1.3 does not snap geometry or alter the curve evaluator. The reviewed
`16 primary / 8 complex / 16→8 adaptive` policy remains guidance for later
authoring/Hollow work. Grid and thickness remain separate.

The profile/reference split allows future Deck Regions to contain objects with
different selections and allows stacked objects to reuse a profile at different
Z positions. M8.1.3 adds no Deck, connector, Door, GUI, override, rollback, or
project-file implementation.

Evidence remains in `profiles/doom3_dimensions_v1_1.json`,
`docs/doom3_dimensional_profile_d5_1.md`, and
`[historical local artifact; not distributed]`; those historical artifacts are not
runtime dependencies and were not modified.
