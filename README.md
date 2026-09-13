# Doom Map Designer — Beta 0.2.5

Doom Map Designer (DMD) is a desktop map-authoring and blockout tool for
**Doom 3 / idTech4**. Create or import architectural SVG geometry, assign
semantics and Decks, preview extrusion, edit physical Brushes, and export a
Doom 3 `Version 2` / `brushDef3` MAP for further work in DoomEdit.

DMD complements DoomEdit; it does not replace engine-side validation or final
level polish. Target public version: **Beta 0.2.5**.
Internal development milestone: **M15.10**. Publication review is still pending;
no public release is declared by this version update.

## Workspaces and capabilities

| Workspace | Current purpose |
| --- | --- |
| SVG | Conceptual/vector authoring, SVG import, semantic assignment and Deck organization. |
| 2.5D | Configure vertical construction, Preview Extrusion and Generate Brushes. |
| Brush | Manual/generated physical geometry editing, supported transforms/construction, materials and technical objects. |
| 3D | Viewing/navigation foundation; the M16 production workspace and OBJ Import V1 are not implemented. |

- Native `.dmd` projects, Undo/Redo and dockable panels.
- Supported semantic Room/Corridor construction, Solid/Hollow extrusion,
  convex decomposition and Brush Safety.
- Authored Polygon/Polyline construction foundation: compatible closed contours
  can form Brushes. This is **not authored-guide CSG**.
- PK4/VFS material browsing, per-face assignment and texture-size presets with
  advanced mapping controls.
- Player Spawn placement groundwork, lights and contextual Visportal tools.
- Canonical Doom 3 MAP export.

Typical workflow: **SVG → semantics/Deck → 2.5D preview → Generate → Brush
editing/materials → save project → export MAP → DoomEdit/dmap**.

## Grid editing

The DoomEdit-like world grid shares its origin across sizes, including Grid 8
and Grid 16. Zoom changes the view, **not the active Grid size**.
Snap ON means **Grid only**; Snap OFF permits free movement.
AutoSnap and Smart Guides are not active runtime features in this candidate.
Independent gestures have separate Undo transactions. Ctrl+Tab cycles views.

## Game content and materials

Configure the Doom 3 Game Path in settings. DMD reads supported loose assets and
PK4 archives through its VFS without requiring extraction. Game data is not
included; the editor can run without a game installation.

Previews are not a complete Doom 3 shader renderer. Opaque, perforated,
translucent and unclassified categories help identify material behavior but do
not prove enclosure sealing. Validate exported maps with `dmap`.

## Known limitations

- Full authored Polygon/Polyline Node editing is incomplete.
- Corner Radius, including per-node work, is experimental and needs correction.
  Do not assume production reliability or CSG compatibility.
- Player Spawn mouse placement needs continued packaged manual verification.
  Point/Projected Lights and Visportal workflows were not fully manually
  validated in the latest publication pass.
- Authored Polygon/Polyline → CSG is postponed to M15.11. Evaluation identified
  correctness work in `PhysicalCSGService`, especially non-axis Boolean geometry
  and preservation of unselected group components. Existing CSG tools are not
  a guarantee of arbitrary Boolean correctness.
- M16 production 3D and OBJ import have not started. General MAP import and
  complete gameplay tooling remain later roadmap work.
- Brush Safety does not guarantee leak-free maps or replace engine validation.

## Run from source

Use Python 3.11 or newer; the documented development range is 3.11–3.13.
From a clean checkout on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m dmd.gui
```

Run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Windows packaging uses the same environment and the supported PySide6/Nuitka
toolchain. The first build may install/download build tools:

```powershell
.\.venv\Scripts\python.exe scripts\build_windows.py --mode gui
```

This compiles/packages the Python application modules and classes together;
do not compile each class separately. Close DMD before rebuilding.
The executable is `dist/windows/DMD.dist/DMD.exe`. Keep the entire
`DMD.dist` folder, including DLLs and Qt plugins, with the EXE.
The script runs a packaged smoke test by default. Source changes require a
new build to appear in the EXE.

See [Windows build guidance](docs/m13_6_windows_executable.md).
Build output is local; binary distribution has separate licensing gates.

## Testing and validation

DMD maintains an automated regression suite alongside DoomEdit/idTech4 reference
comparisons, geometry checks, packaged load/save smoke tests and milestone-based
manual validation. Automated success does not imply every UI workflow has passed
manual acceptance. See [Testing and validation](docs/testing_and_validation.md).

## Public project structure

- `src/dmd/`: application and geometry.
- `tests/`: regressions, canonical fixtures and test helpers.
- `docs/`: architecture, workflows, limitations and release history.
- `scripts/`, `packaging/`: build and source-selection tooling.
- `profiles/`, `templates/`: configuration and SVG templates.
- Runtime assets are included only when needed; no game assets are bundled.

See the [roadmap](docs/DMD_Roadmap.md), [changelog](CHANGELOG.md),
[native project format](docs/m12_native_project_format.md) and
[Beta 0.2.5 release-note draft](docs/releases/m15.10-public-preview.md).
Older milestone documents are historical records, not current feature promises.

## License and project status

Doom Map Designer is licensed under the [MIT License](LICENSE).
Copyright (c) 2026 Hexzos. The software is provided "as is", without warranties;
see LICENSE for the complete warranty and liability disclaimer.

Publication remains blocked pending fixture/provenance review and applicable
binary-distribution obligations. DMD's MIT license does not replace dependency
licenses or grant rights to game assets.
Review [Third-Party Notices](THIRD_PARTY_NOTICES.md) and the
[public source manifest](docs/public_repository_manifest.md) before staging.

DMD is independent and not affiliated with or endorsed by id Software or the
referenced editors. Doom 3/idTech4 and other product names identify their
respective owners' products. No game-data redistribution rights are granted.
