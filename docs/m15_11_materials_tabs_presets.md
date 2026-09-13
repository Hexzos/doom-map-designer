# Materials — texture selector and preset mapping

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

Materials remains one global, native dock. Its internal tabs are now:

1. **Textures**: the existing folder/thumbnail browser and material assignment.
2. **Texture Mapping**: selection-scoped size presets, Fit Once, and Advanced.

The old Inspector button and modal dialog were removed, not kept hidden.
Both tabs use the same existing VFS/browser instance. Mapping follows the
current compatible Brush, group/multiple selection, or Face selection.

## Normal workflow

Choose Small, Medium, Large, Extra Large, or Very Large, then Apply Preset.
Choosing a preset by itself is non-mutating. Presets use 64, 128, 256, 512
and 1024 world units per repeat on both texture axes respectively.

Fit Once on Each Face remains available; it fits separately to each face and
may stretch the image to match its bounds.

## Advanced

Advanced is a real collapsed group, not another tab or disabled placeholder.
It reveals independent X/Width and Y/Height values and Apply Custom Size.
These are texture axes U/V, not object dimensions. Existing custom limits
remain 1–65536 u.

Each Apply/Fit uses the existing surface command and is one Undo transaction.
Tabs, dropdown selection and uncommitted custom edits do not mutate the
project or add Undo entries. Mapping targets are refreshed after selection,
content and project changes; empty/locked targets disable actions with a reason.

## Validation

- 17 focused Qt/surface/dock tests passed.
- Full suite: 1556 passed, 0 failed, 390.08 seconds.
- Qt tests use the actual Materials tab bar and controls, not the retired dialog.
- Coverage includes multi-group presets, Advanced expansion/custom X/Y,
  face fitting, Undo/Redo, persistence, non-mutating draft changes, shared
  instance across SVG/2.5D/Brush/3D and floating/reset-layout relations.
- Windows package rebuilt; canonical packaged load/save smoke PASS.
- Manual visual acceptance of the new executable is not claimed.

No changes to source SVG geometry, CSG, FOV, Move/Grid/Snap or UV mathematics.
