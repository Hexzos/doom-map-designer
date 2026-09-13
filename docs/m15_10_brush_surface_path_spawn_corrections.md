# M15.10 — Brush surfaces, authored paths and Player Spawn corrections

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Implemented

- Brush viewport textures use each physical face's authoritative SurfaceState
  and brushDef3 texture matrix. Projective UV-to-viewport mapping replaces
  screen-space wallpaper filling. Group members retain their own surfaces.
- Geometry, source SVGs, MAP exporter, FOV and SVG Move/Grid/Snap are unchanged.
  Untextured/wireframe brushes retain the inexpensive previous hull renderer.
- Materials browser filters unrelated file types without removing declarations
  from the authoritative VFS/material registry or changing export resolution.
- Delete/Backspace routes Brush-authored paths to an undoable authored-path
  command rather than trying to delete them as physical brushes.
- Player Spawn R uses mouse displacement for world-Z yaw; Enter and LMB dispatch
  through the same rotation command. Esc/RMB discard preview, and Undo/Redo
  preserve the committed angle. Technical scale handles are not exposed.
- Validation warns on additional Player Spawn records and identifies the first
  authored start. This is advisory: no existing entity is deleted, disabled or
  silently omitted from export. Enforced single-player/multiplayer spawn policy
  is not introduced in this correction.

## Verification

- Complete regression run: 1549 passed, 0 failed, 422.49 seconds.
  Collection preceded the final two additional regression tests.
- Final focused run after the untextured fast-path and shared confirmation
  refinements: 49 passed, 0 failed, 12.23 seconds. This includes the additional
  rendered-pixel and multiple-spawn warning tests.
- Actual Qt key/mouse events cover path deletion, rotation mouse preview,
  LMB/Enter commit, cancellation, Undo/Redo.
- Render tests check both projective mapping at interior face points and
  actual viewport pixel colors at fixed world-face positions before/after
  moving Freecam.
- No manual visual acceptance or fresh Doom 3 dmap run is claimed here.
  Manual acceptance should verify grouped brushes with real PK4 materials,
  rotation arrow feedback, and Delete/Backspace on user-authored paths.

## Packaged application

- Final Windows rebuild: success; packaged load/save smoke: PASS.
- Product executable: `dist/windows/DMD.dist/DMD.exe`; no duplicate
  `windows_entry.exe` remains in the bundle.
- SHA256: `C829A0B9C6F4EDDA6BCD4E62F448FB0FE50BD94DA04EA6D60B9AF2EAC1076390`.
- Nonblocking deployment warnings: Qt project file and dumpbin unavailable.
  The final executable still completed the packaged smoke successfully.

## Coordinate reference

The UV basis follows the mathematical brushDef3 convention documented by
idMapBrushSide::GetTextureVectors in the original Doom 3 MapFile source:
https://github.com/id-Software/DOOM-3/blob/master/neo/idlib/MapFile.cpp

No second exporter or shader evaluation pipeline was introduced.
