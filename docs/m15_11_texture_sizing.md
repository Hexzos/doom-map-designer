# Texture sizing UI — implementation and verification

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

This records the original modal UI. The current UI is documented in
[Materials tabs and presets](m15_11_materials_tabs_presets.md); Texture Mapping
now lives in Materials rather than Inspector.

## Usage

Select an individual physical Brush, multiple Brushes / groups, or a Face.
Open Inspector → Texture Mapping.

- Width / Height per repeat: world units occupied by one image repeat.
  Range 1–65536 u; larger values mean less tiling. Apply Size commits one
  transaction and preserves material identity, UV shifts, rotation and flip sign.
- Fit Once on Each Face: computes the actual plane-local bounds separately for
  every face, including nonzero/negative origins; maps those bounds to 0..1 UV.
  One image covers each face; differing aspect ratios may stretch the image.
  Fit resets rotation/shift as required for that fit, not brush geometry.
- Closing without Apply/Fit leaves project and Undo untouched.
- The existing SetSurfaceStateCommand is authoritative for committed data;
  Undo now also restores prior physical-override/provenance properties.
- Existing DMD serialization and canonical MAP exporter consume the same
  SurfaceState matrices. No separate rendering-only scale was added.

## Verification

Full suite: 1554 passed, 0 failed, 325.91 seconds.
Focused surface/Qt tests: 10 passed; full suite includes these tests.

Real Qt tests cover opening the modal from Inspector, applying size to
multiple physical groups, per-face fit at nonzero/negative coordinates,
no geometry mutation, Undo/Redo, source provenance restoration, save/reload
and closing without applying.

Windows compilation completed. Initial finalization failed with WinError 32
because the existing package was in use. After the user closed DMD, the
already compiled package was copied and its canonical load/save smoke passed.

Executable: dist/windows/DMD.dist/DMD.exe.
Manual visual acceptance and new Doom 3 dmap validation are not claimed.
No change to SVG movement, Grid, AutoSnap, Smart Guides or FOV.

## Separate M15.11 scope

Authored Polygon/Polyline CSG was evaluated, not enabled. See
[m15_11_authored_csg_evaluation.md](m15_11_authored_csg_evaluation.md)
for service reuse, reproduced Boolean correctness failure, ownership issue,
Through Target strategy, preview/Undo requirements and unsupported cases.
