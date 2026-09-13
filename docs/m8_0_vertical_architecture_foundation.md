# M8.0 Vertical Architecture Foundation

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M8.0 extends the validated M7.7 boundary, extrusion, brush, and hybrid-patch
pipeline with explicit object-local vertical semantics. It does not import the
D5.1 profile into runtime behavior. D5.1 remains research evidence for M8.1.

## Architecture

```text
SVG 2D
  |
  v
Semantic Room / Corridor
  |
  +-- XY Boundary
  |
  +-- Vertical Parameters
        |
        +-- base_z
        +-- clear_height
        +-- structural thickness
  |
  v
Geometry Generation
  |
  +-- brushes
  +-- patches
  |
  v
Doom 3 .map
```

`VerticalParameters` is an immutable value object. `base_z` is the finished
local floor plane. `clear_height` is the usable separation from that plane to
the clear ceiling plane. Floor, ceiling, and wall thickness remain distinct
structural dimensions and must all be finite and positive; `base_z` must be
finite and `clear_height` finite and greater than zero. Values are neither
clamped nor grid-snapped.

The derived planes follow the existing DMD structural convention:

- `floor_clear_z = base_z`
- `ceiling_clear_z = base_z + clear_height`
- `structural_bottom_z = base_z - floor_thickness`
- `structural_top_z = ceiling_clear_z + ceiling_thickness`
- walls span `floor_clear_z..ceiling_clear_z`

Room and Corridor retain the historical constructor names `z` and `height` so
existing callers and SVG materialization remain byte-compatible. Their M8
semantic aliases are `base_z` and `clear_height`, and geometry generation reads
an object-local `VerticalParameters` snapshot. Existing SVG remains 2D and
receives the same importer defaults. The ordinary Doom 3 map format is
unchanged and contains no DMD-only vertical metadata.

Hybrid curved-wall patches use the same local clear planes as their structural
proxy brushes. Boundary evaluation, adaptive resolution, patch tessellation,
and the M7.7 brush-plus-patch strategy are unchanged.

## Example

| Object | base_z | clear_height | clear ceiling |
|---|---:|---:|---:|
| Room A | 0 | 160 | 160 |
| Corridor | 0 | 192 | 192 |
| Room B | 0 | 256 | 256 |
| Room C | 192 | 160 | 352 |

Room C is merely an independently positioned spatial object; it is not a
Deck. The generated example is
`[historical local artifact; not distributed]`.

## Compatibility and legacy classification

Runtime thickness and height inputs are unchanged from M7.7. The earlier Deck,
`deck_id`, and `z_offset` path is compatible legacy functionality: it may still
resolve an object's base plane, but M8.0 does not create, infer, or expand Deck
semantics. Explicit object Z continues to take precedence.

## Exclusions and future work

M8.0 deliberately excludes height-profile selection, D5.1 runtime defaults,
Deck/stack inference, stairs, ramps, lifts, shafts, vertical connectors, Door
semantics, profile-aware Hollow, GUI work, `.dmd`, and a 3D editor. M8.1 may add
authoring height profiles; M8.2–M8.7 may build higher-level semantics on these
coordinates only after DoomEdit/dmap validation.
