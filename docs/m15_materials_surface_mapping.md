# M15 — Materials and Surface Mapping

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

M15 attaches rendering state to physical brush faces. Semantic Rooms,
Corridors and Solids may choose generation defaults, but materials are neither
semantic identity nor geometry. Every `Brush` keeps its established ordered
planes and an equally sized list of `SurfaceState` values.

`SurfaceState` stores the canonical Doom 3 material name plus Shift U/V, Scale
U/V, rotation, mapping mode and provenance. The exporter converts these finite
editor parameters to the authoritative brushDef3 2×3 texture matrix. Scale
cannot be zero; negative scale is intentionally supported. Reset restores the
canonical 0.125 projection without changing material or geometry. Fit 1×1 and
edge/center alignment are deterministic per-face operations and do not assume
that the face is axis aligned.

## Discovery and browser

`MaterialRegistry` consumes `material_paths` from the active project authoring
profile. When absent, it derives Base and Mod roots from `game_root`,
`base_path`, and `mod_paths`; no installation path is hardcoded. It scans `.mtr`
files once, indexes canonical names case-insensitively, retains source/provenance,
and resolves duplicate definitions by configured precedence (later/higher
precedence wins). Search uses the cached index. Reload or a changed file
signature invalidates it. Unknown shader directives are ignored without hiding
the material.

The non-modal Materials dock provides search, current material, source kind,
reload and assignment to selected brushes. Preview is classified as
`PREVIEW_UNAVAILABLE` in this milestone unless a trustworthy image resolver is
available; DMD does not pretend to render procedural or multi-stage shaders.

## Commands and persistence

Face, brush and multi-brush assignment share undoable surface commands.
Mapping, reset, fit, align and paste also use the same transaction boundary.
Manual surface edits mark generated Physical World objects as modified through
the existing override mechanism. `.dmd` persists non-default face states;
legacy V1 files without `surfaces` load with their prior brush material and
retain byte-stable serialization until a face is edited. Missing material
definitions never replace the stored/exported name.

## CSG and technical surfaces

CSG faces matching an unchanged source plane retain material and mapping.
Subtract assigns newly exposed faces from the cutter. Intersect and Merge use
matching source faces, then the first source as fallback. Split/Clip and Shell
preserve matching source faces and initialize new faces from the source.
Face extrusion initializes new faces from the extruded face. Every policy
produces a finite initialized matrix. Visportal brushes keep one authoritative
portal face using `textures/editor/visportal`; their remaining structural faces
use caulk so dmap does not interpret multiple sides as area portals. Current
Material never overrides either technical assignment.

## Validation and limitations

`MaterialValidator` distinguishes missing definitions from invalid/empty or
non-finite mapping and supplies brush/face context to the Problems panel.
Fixtures use synthetic material names and bundle no Doom 3 textures or PK4
data. M15 does not implement a shader renderer, continuous multi-face unwrap,
texture painting, or the M16 textured 3D workspace. Engine validation remains
a manual step on a legally installed Doom 3 toolchain.

The completed manual engine receipt is stored at
`[historical local artifact; not distributed]`. The final material
reference and technical-material fixtures completed dmap, generated `.proc`
and `.cm`, and reported no leaks, degenerate brushes, or fatal geometry errors.
Real areaportal topology is validated independently by
`dmd_m15_2_visportal_visibility.map`; the material fixtures intentionally keep
a topology-neutral caulk shell so missing synthetic shaders never become
structural sealing authority.
